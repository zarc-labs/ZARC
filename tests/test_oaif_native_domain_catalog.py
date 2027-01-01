# SPDX-License-Identifier: Apache-2.0
import unittest
from hashlib import sha256

from engineering.integration.oaif_domain_catalog import admit_domain_catalog
from engineering.integration.oaif_native import canonical_artifact_bytes


class DomainCatalogTests(unittest.TestCase):
    def test_explicit_local_library_identity(self):
        library={"library":"sample","version":"1.0.0","units":[],"quantities":[],"frames":[],
                 "types":[{"id":"Name","kind":"boundedText","maxUtf8Bytes":4}]}
        def shape(name):
            return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"urn:test:"+name,"type":"object"}
        schemas={"semantic-library":shape("library"),"domain-catalog":shape("catalog")}
        item={"id":"local","document":library,"digest":sha256(canonical_artifact_bytes(library)).hexdigest()}
        doc={"libraries":[item],"records":[{"id":"r","fields":[{"id":"x","type":{"library":"local","member":"Name"}}],"value":{"x":"é"}}]}
        self.assertEqual(admit_domain_catalog(doc,schemas),"ADMIT")
        doc["records"][0]["fields"][0]["type"]["library"]="missing"
        self.assertEqual(admit_domain_catalog(doc,schemas),"DOMAIN_REFERENCE")
