from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class IpkIndexSignatureContractTests(unittest.TestCase):
    def test_opkg_signature_covers_uncompressed_index(self):
        """opkg verifies Packages.sig against the decompressed Packages bytes.

        Verified twice during the 3.1.0 RC cloud acceptance:

        * the published OpenWrt 24.10.8 feed signature verifies with
          ``usign -V -m Packages -x Packages.sig`` and fails against
          ``Packages.gz`` (``gzip -dc Packages.gz | cmp - Packages`` is byte
          identical, so only the signed object differs);
        * a real 24.10.8 guest rejected a gz-signed index with
          "Signature check failed" and accepted the same key re-signing the
          uncompressed index with "Signature check passed".

        Signing the .gz therefore publishes a feed that real devices refuse.
        """

        workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        ipk_block = workflow.split('if [ "$PACKAGE_FORMAT" = ipk ]; then', 1)[1].split(
            'elif [ "$PACKAGE_FORMAT" = apk ]; then', 1
        )[0]

        self.assertIn("gzip -9nc Packages > Packages.gz", ipk_block)
        self.assertIn("gzip -dc Packages.gz | cmp - Packages", ipk_block)
        self.assertIn("usign -S -m Packages -s", ipk_block)
        self.assertIn("usign -V -m Packages -p", ipk_block)
        self.assertNotIn("usign -S -m Packages.gz", ipk_block)
        self.assertNotIn("usign -V -m Packages.gz", ipk_block)


if __name__ == "__main__":
    unittest.main()
