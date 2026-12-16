# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes,sha256_bytes,write_json
from engineering.services.evidence import record
from engineering.services.trust import openssl,sign_development,verify_detached
from engineering.services.signed_evidence import verify_signed
from engineering.services.signed_update import admit
from engineering.services.deployment import State,activate,health

class SignatureTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.key=self.root/"private.pem";self.public=self.root/"public.pem"
        openssl("genpkey","-algorithm","ED25519","-out",self.key)
        openssl("pkey","-in",self.key,"-pubout","-out",self.public)
        self.pem=self.public.read_bytes();self.anchor=sha256_bytes(self.pem)
    def test_signed_record_preserves_source_result(self):
        folder=self.root/"record";folder.mkdir();(folder/"raw.txt").write_text("negative test fixture")
        r=record(folder,identity="case1",configuration={"fixture":1},observations=["raw.txt"],
                 source_commit="a"*40,environment="SYNTHETIC_HOST",state="FAIL")
        write_json(folder/"record.json",r)
        data=(folder/"record.json").read_bytes()
        sig=sign_development(data,self.key)
        p=self.root/"signature";p.write_bytes(sig)
        result=verify_signed(folder,p,self.public,self.anchor)
        self.assertEqual(result["signature"],"PASS");self.assertEqual(result["source_result"],"FAIL")
        self.assertEqual(result["acceptance"],"NOT RUN")
        for payload,signature,anchor in ((data+b"x",sig,self.anchor),(data,bytes([sig[0]^1])+sig[1:],self.anchor),
                                        (data,sig,"0"*64)):
            with self.assertRaises(ValueError):verify_detached(payload,signature,self.pem,anchor)
        (folder/"raw.txt").write_text("altered")
        with self.assertRaises(ValueError):verify_signed(folder,p,self.public,self.anchor)
    def test_signed_update_scope_and_recovery(self):
        artifact=b"candidate non-executable bench bytes"
        m={"schema":"zarc.signed-update/1","target":"bench","configuration_sha256":"a"*64,
           "artifact_sha256":sha256_bytes(artifact),"counter":2}
        data=canonical_bytes(m);sig=sign_development(data,self.key)
        initial=State("b"*64,1)
        kwargs={"expected_target":"bench","expected_configuration":"a"*64,
                "compatible":True,"maintenance_authorized":True}
        state,proof=admit(initial,data,sig,self.pem,self.anchor,artifact,**kwargs)
        self.assertFalse(proof["physical_activation_authority"])
        active=activate(state,m["artifact_sha256"])
        self.assertEqual(health(active,healthy=False,observed_digest=m["artifact_sha256"],recovery_digest="b"*64),initial)
        for override in ({"expected_target":"other"},{"expected_configuration":"c"*64},{"compatible":False},
                         {"maintenance_authorized":False}):
            with self.assertRaises(ValueError):admit(initial,data,sig,self.pem,self.anchor,artifact,**{**kwargs,**override})
        with self.assertRaises(ValueError):admit(initial,data,sig,self.pem,self.anchor,artifact+b"x",**kwargs)

    def test_signed_metadata_rejects_ambiguous_json(self):
        artifact = b"candidate bench bytes"
        metadata = {"schema": "zarc.signed-update/1", "target": "bench",
                    "configuration_sha256": "a"*64,
                    "artifact_sha256": sha256_bytes(artifact), "counter": 2}
        data = canonical_bytes(metadata)
        initial = State("b"*64, 1)
        kwargs = {"expected_target": "bench", "expected_configuration": "a"*64,
                  "compatible": True, "maintenance_authorized": True}
        variants = (
            (data[:-1] + b',"counter":2}', "duplicate JSON key"),
            (data.replace(b'"counter":2', b'"counter":NaN'), "nonfinite JSON value"),
        )
        for payload, reason in variants:
            with self.subTest(reason=reason):
                signature = sign_development(payload, self.key)
                with self.assertRaisesRegex(ValueError, reason):
                    admit(initial, payload, signature, self.pem, self.anchor,
                          artifact, **kwargs)

if __name__ == "__main__":
    unittest.main()
