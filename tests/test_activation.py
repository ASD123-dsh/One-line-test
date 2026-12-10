import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import rsa

from licensing.activation import (
    ActivationService,
    PUBLIC_KEY_PEM,
    get_current_device_code,
    get_default_license_path,
    normalize_device_code,
    verify_activation_code,
)


# 仅用隔离测试密钥生成的合成验签向量；不含私钥，也不能通过正式公钥验签。
TEST_PUBLIC_KEY_PEM = """-----BEGIN RSA PUBLIC KEY-----
MEgCQQCCtHwJe61T6XezL9bExbNGYvtrJCUHDKaHZLQE4tImr8WvlVf7bB9H0BeG
DIBaX7HK2u5a5J0PDS7FGDqXg1tbAgMBAAE=
-----END RSA PUBLIC KEY-----"""
LEGACY_TOKEN = (
    "dlVBn0GzunwkA2CDJ2VJ0lG80dKk6BdVBILlJtxfN1-rfnbD6z7gdcAOc0zFheMyXwjMkxx2"
    "7WgYey7J_iJ6MA"
)
TIMED_TOKEN = (
    "eyJkZXZpY2VfY29kZSI6IjEyMzQ1Njc4LTEyMzQtNTY3OC0xMjM0LTU2NzgxMjM0NTY3OCIs"
    "ImV4cGlyZXNfYXQiOiIyMDI2LTA1LTE4VDIxOjAwOjAwIiwiaXNzdWVkX2F0IjoiMjAyNi0w"
    "NS0xMVQyMTowMDowMCIsInNjb3BlIjoic2lmZXhlLW9mZmxpbmUtYWN0aXZhdGlvbi12MiIs"
    "InZlcnNpb24iOjJ9.XbtRvRka3_xo3OZuDeAKBmsQj0YUvng6xKeHfUhCT7X26CFMYm0a570"
    "eqGofz_-RY-nMpcAyDKYxbvLXVicSZQ"
)


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.public_key = rsa.PublicKey.load_pkcs1(TEST_PUBLIC_KEY_PEM.encode("ascii"))
        self.device_code = "12345678-1234-5678-1234-567812345678"
        self.fixed_now = datetime(2026, 5, 11, 21, 0, 0)

    def test_verify_legacy_activation_code(self):
        self.assertTrue(
            verify_activation_code(self.device_code, LEGACY_TOKEN, self.public_key)
        )

    def test_activation_code_rejects_different_device(self):
        self.assertFalse(
            verify_activation_code(
                "87654321-4321-8765-4321-876543218765",
                LEGACY_TOKEN,
                self.public_key,
            )
        )

    def test_time_limited_activation_code_verifies_before_expiry(self):
        self.assertTrue(
            verify_activation_code(
                self.device_code,
                TIMED_TOKEN,
                self.public_key,
                now=self.fixed_now + timedelta(days=3),
            )
        )

    def test_time_limited_activation_code_rejects_after_expiry(self):
        self.assertFalse(
            verify_activation_code(
                self.device_code,
                TIMED_TOKEN,
                self.public_key,
                now=self.fixed_now + timedelta(days=7),
            )
        )

    def test_synthetic_codes_are_not_valid_for_production_key(self):
        """公开回归样例绝不能激活正式客户端。"""
        production_key = rsa.PublicKey.load_pkcs1(PUBLIC_KEY_PEM.encode("ascii"))
        for token in (LEGACY_TOKEN, TIMED_TOKEN):
            self.assertFalse(
                verify_activation_code(self.device_code, token, production_key, now=self.fixed_now)
            )

    def test_activation_service_persists_valid_license(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            license_path = Path(temp_dir) / "activation_license.json"

            service = ActivationService(
                public_key_pem=self.public_key.save_pkcs1().decode("ascii"),
                license_path=license_path,
                device_code_provider=lambda: self.device_code,
                now_provider=lambda: self.fixed_now,
            )

            success, message = service.activate(TIMED_TOKEN)

            self.assertTrue(success, message)
            self.assertTrue(service.is_activated())
            self.assertEqual(service.get_remaining_validity_text(), "7天")

    def test_activation_service_rejects_expired_license(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            license_path = Path(temp_dir) / "activation_license.json"

            service = ActivationService(
                public_key_pem=self.public_key.save_pkcs1().decode("ascii"),
                license_path=license_path,
                device_code_provider=lambda: self.device_code,
                now_provider=lambda: self.fixed_now + timedelta(days=8),
            )

            success, message = service.activate(TIMED_TOKEN)

            self.assertFalse(success)
            self.assertIn("过期", message)

    def test_activation_service_rejects_malformed_record_without_crashing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            license_path = Path(temp_dir) / "activation_license.json"
            license_path.write_text(
                json.dumps({"device_code": 123, "activation_code": []}),
                encoding="utf-8",
            )
            service = ActivationService(
                public_key_pem=self.public_key.save_pkcs1().decode("ascii"),
                license_path=license_path,
                device_code_provider=lambda: self.device_code,
            )

            self.assertFalse(service.is_activated())

    def test_atomic_save_failure_preserves_existing_license_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            license_path = Path(temp_dir) / "activation_license.json"
            original_content = '{"existing": true}'
            license_path.write_text(original_content, encoding="utf-8")
            service = ActivationService(
                public_key_pem=self.public_key.save_pkcs1().decode("ascii"),
                license_path=license_path,
                device_code_provider=lambda: self.device_code,
                now_provider=lambda: self.fixed_now,
            )

            with patch(
                "licensing.activation.os.replace",
                side_effect=OSError("replace failed"),
            ):
                success, message = service.activate(LEGACY_TOKEN)

            self.assertFalse(success)
            self.assertIn("保存失败", message)
            self.assertEqual(license_path.read_text(encoding="utf-8"), original_content)
            self.assertEqual(list(license_path.parent.glob("*.tmp")), [])

    def test_normalize_device_code_formats_plain_hex(self):
        self.assertEqual(
            normalize_device_code("12345678123456781234567812345678"),
            "12345678-1234-5678-1234-567812345678",
        )

    def test_activation_service_caches_device_code_lookup(self):
        call_count = {"value": 0}

        def provider():
            call_count["value"] += 1
            return self.device_code

        service = ActivationService(
            public_key_pem=self.public_key.save_pkcs1().decode("ascii"),
            license_path=Path(tempfile.gettempdir()) / "unused_activation_license.json",
            device_code_provider=provider,
        )

        self.assertEqual(service.get_device_code(), self.device_code)
        self.assertEqual(service.get_device_code(), self.device_code)
        self.assertEqual(call_count["value"], 1)

    def test_default_license_path_lookup_has_no_directory_side_effect(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            appdata_path = Path(temp_dir) / "missing-appdata"
            with patch.dict(os.environ, {"APPDATA": str(appdata_path)}):
                license_path = get_default_license_path()

            self.assertEqual(
                license_path,
                appdata_path / "AD仪表一线通协议测试工具" / "activation_license.json",
            )
            self.assertFalse(license_path.parent.exists())

    def test_device_code_lookup_stops_after_first_valid_command(self):
        with patch(
            "licensing.activation._run_identifier_command",
            return_value=self.device_code,
        ) as command_mock:
            with patch("licensing.activation._read_windows_machine_guid") as registry_mock:
                device_code = get_current_device_code()

        self.assertEqual(device_code, self.device_code)
        command_mock.assert_called_once()
        registry_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
