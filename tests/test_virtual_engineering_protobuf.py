# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import canonical_bytes
from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_protobuf import (
    export_protobuf_measurement, import_protobuf_measurement,
)


def _protobuf_available():
    try:
        return importlib.util.find_spec("google.protobuf") is not None
    except ModuleNotFoundError:
        return False


def _independent_file_class():
    # Independent descriptor declaration, with different message and field names.
    # The field tags and types alone identify the documented offline layout.
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory, text_format
    descriptor = text_format.Parse('''
        name: "fictional_measurements.proto"
        package: "fictional"
        syntax: "proto2"
        message_type { name: "SignedPair"
          field { name: "n" number: 1 label: LABEL_OPTIONAL type: TYPE_SINT64 }
          field { name: "d" number: 2 label: LABEL_OPTIONAL type: TYPE_UINT64 }
        }
        message_type { name: "UnsignedPair"
          field { name: "n" number: 1 label: LABEL_OPTIONAL type: TYPE_UINT64 }
          field { name: "d" number: 2 label: LABEL_OPTIONAL type: TYPE_UINT64 }
        }
        message_type { name: "Sample"
          field { name: "metadata" number: 1 label: LABEL_OPTIONAL type: TYPE_BYTES }
          field { name: "raw_value" number: 2 label: LABEL_OPTIONAL type: TYPE_MESSAGE type_name: ".fictional.SignedPair" }
          field { name: "raw_error" number: 3 label: LABEL_OPTIONAL type: TYPE_MESSAGE type_name: ".fictional.UnsignedPair" }
          field { name: "base_value" number: 4 label: LABEL_OPTIONAL type: TYPE_MESSAGE type_name: ".fictional.SignedPair" }
          field { name: "base_error" number: 5 label: LABEL_OPTIONAL type: TYPE_MESSAGE type_name: ".fictional.UnsignedPair" }
        }
        message_type { name: "Artifact"
          field { name: "edition" number: 1 label: LABEL_OPTIONAL type: TYPE_STRING }
          field { name: "header" number: 2 label: LABEL_OPTIONAL type: TYPE_BYTES }
          field { name: "samples" number: 3 label: LABEL_REPEATED type: TYPE_MESSAGE type_name: ".fictional.Sample" }
          field { name: "future_note" number: 4 label: LABEL_OPTIONAL type: TYPE_STRING }
        }
        ''', descriptor_pb2.FileDescriptorProto())
    pool = descriptor_pool.DescriptorPool()
    pool.Add(descriptor)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("fictional.Artifact"))


@unittest.skipUnless(_protobuf_available(), "optional google.protobuf dependency unavailable")
class ProtobufMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}
        self.fixture = json.loads((Path(__file__).parent / "fixtures" / "oaif7" /
                                   "cross-document-series.example.json").read_text(encoding="utf-8"))

    def test_round_trip_documents_and_independent_reader(self):
        cls = _independent_file_class()
        for key in ("referenceDocument", "candidateDocument"):
            document = self.fixture[key]
            binary = export_protobuf_measurement(document, self.schemas)
            self.assertEqual(import_protobuf_measurement(binary, self.schemas), document)
            self.assertEqual(export_protobuf_measurement(document, self.schemas), binary)
            parsed = cls.FromString(binary)
            self.assertEqual(parsed.edition, "zarc.protobuf-measurement/1")
            self.assertEqual(len(parsed.samples), len(document["measurements"]))
            for record, sample in zip(document["measurements"], parsed.samples):
                if record["quality"] == "unavailable":
                    self.assertFalse(sample.HasField("raw_value"))
                else:
                    self.assertTrue(sample.HasField("raw_value"))
                    self.assertEqual(sample.raw_value.n, int(record["value"]["numerator"]))
                    self.assertEqual(sample.raw_value.d, int(record["value"]["denominator"]))

    def test_independent_generated_artifact_at_integer_extremes(self):
        doc = deepcopy(self.fixture["referenceDocument"])
        doc["measurements"] = [doc["measurements"][0]]
        row = doc["measurements"][0]
        row.update(value={"numerator": "-9223372036854775808", "denominator": "1"},
                   canonicalValue={"numerator": "-9223372036854775808", "denominator": "1"},
                   absoluteUncertainty={"numerator": "18446744073709551615", "denominator": "1"},
                   canonicalUncertainty={"numerator": "18446744073709551615", "denominator": "1"})
        header = {k: v for k, v in doc.items() if k != "measurements"}
        meta = {k: v for k, v in row.items() if k not in
                {"value", "canonicalValue", "absoluteUncertainty", "canonicalUncertainty"}}
        artifact = _independent_file_class()(edition="zarc.protobuf-measurement/1", header=canonical_bytes(header))
        sample = artifact.samples.add(metadata=canonical_bytes(meta))
        sample.raw_value.n = sample.base_value.n = -(2**63)
        sample.raw_value.d = sample.base_value.d = 1
        sample.raw_error.n = sample.base_error.n = 2**64 - 1
        sample.raw_error.d = sample.base_error.d = 1
        self.assertEqual(import_protobuf_measurement(artifact.SerializeToString(), self.schemas), doc)

    def test_zero_present_is_not_missing(self):
        doc = deepcopy(self.fixture["referenceDocument"])
        doc["measurements"] = [doc["measurements"][0], doc["measurements"][3]]
        for name in ("value", "canonicalValue", "absoluteUncertainty", "canonicalUncertainty"):
            doc["measurements"][0][name] = {"numerator": "0", "denominator": "1"}
        binary = export_protobuf_measurement(doc, self.schemas)
        parsed = _independent_file_class().FromString(binary)
        self.assertTrue(parsed.samples[0].raw_value.HasField("n"))
        self.assertEqual(parsed.samples[0].raw_value.n, 0)
        self.assertFalse(parsed.samples[1].HasField("raw_value"))
        self.assertEqual(import_protobuf_measurement(binary, self.schemas), doc)

    def test_version_missing_fields_refusals(self):
        cls = _independent_file_class()
        binary = export_protobuf_measurement(self.fixture["referenceDocument"], self.schemas)
        for mutation in (lambda a: setattr(a, "edition", "other"),
                         lambda a: a.samples[0].raw_value.ClearField("d"),
                         lambda a: setattr(a.samples[0].raw_value, "d", 0),
                         lambda a: setattr(a.samples[3].raw_value, "n", 1),
                         lambda a: setattr(a, "future_note", "unadmitted metadata")):
            changed = cls.FromString(binary)
            mutation(changed)
            with self.assertRaises((ProjectError, ValueError)):
                import_protobuf_measurement(changed.SerializeToString(), self.schemas)
        with self.assertRaises(ProjectError):
            import_protobuf_measurement(b"", self.schemas)


if __name__ == "__main__":
    unittest.main()
