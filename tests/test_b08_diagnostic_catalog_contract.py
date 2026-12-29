# SPDX-License-Identifier: Apache-2.0
"""Contract campaign for the bounded diagnostic service catalog (ZARC-ADOPT-017).

The catalog translation unit is compiled from repository source with whatever
C compiler the host provides and driven through its public ABI. The catalog is
data, not a session: no I/O, no diagnostic request handling and no hardware is
exercised or qualified here.

Skip discipline (source-review remediation 2026-12-29, cluster Z): a skip here
means an input is absent, and it names what was probed -- the catalog source
file and include directory, or no C compiler of COMPILERS on PATH. A compiler
that is present and then fails to build the
translation unit is a contract failure, never a skip: that swallow is how a
broken catalog read as "not run, nothing to see". The authoritative C campaign
remains src/runtime/core/tests.
"""
import ctypes
import shutil
import subprocess
import tempfile
import unittest
from ctypes import c_bool, c_int, c_uint8, c_uint16, c_uint32
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "runtime" / "core" / "src" / "diagnostic_catalog.c"
INCLUDE = ROOT / "src" / "runtime" / "core" / "include"

# The compilers this campaign is willing to drive, in probe order. A skip names this
# list so a reader can tell "no compiler installed" from "compiler misbehaved".
COMPILERS = ("cc", "gcc", "clang")

RESP_UNSUPPORTED = 0x11
RESP_UNAVAILABLE = 0x22
RESP_DENIED = 0x33

# enum zarc_diag_session / enum zarc_diag_semantics ordering per the header.
DIAG_DEFAULT, DIAG_EXTENDED, DIAG_PROGRAMMING, DIAG_SAFETY = range(4)
DIAG_READ, DIAG_WRITE, DIAG_ROUTINE, DIAG_IO_CONTROL = range(4)


class CatalogEntry(ctypes.Structure):
    _fields_ = [("service", c_uint16), ("identifier", c_uint16),
                ("response", c_uint32), ("role_mask", c_uint32),
                ("semantics", c_int), ("session", c_int),
                ("read_only", c_bool), ("available", c_bool)]


class CatalogCode(ctypes.Structure):
    _fields_ = [("dtc", c_uint32), ("service", c_uint16),
                ("identifier", c_uint16), ("failure", c_uint8)]


class DiagnosticCatalog(ctypes.Structure):
    _fields_ = [("entries", CatalogEntry * 8), ("codes", CatalogCode * 6),
                ("count", c_uint8), ("code_count", c_uint8),
                ("version", c_uint32),
                ("unsupported_response", c_uint32),
                ("unavailable_response", c_uint32),
                ("denied_response", c_uint32),
                ("refusals", c_uint32), ("denials", c_uint32),
                ("published", c_bool)]


@unittest.skipUnless(SOURCE.is_file() and INCLUDE.is_dir(),
                     "catalog contract inputs absent: probed %s and %s"
                     % (SOURCE.relative_to(ROOT), INCLUDE.relative_to(ROOT)))
class DiagnosticCatalogContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = next((name for name in COMPILERS if shutil.which(name)), None)
        if compiler is None:
            raise unittest.SkipTest("no C compiler probed on PATH; looked for "
                                    + ", ".join(COMPILERS))
        cls.compiler = compiler
        cls.library = None
        cls.library_path = str(Path(tempfile.mkdtemp(prefix="zarc-b08-catalog-"))
                               / "zarc_diagnostic_catalog.so")
        command = [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                   "-I", str(INCLUDE), "-shared", str(SOURCE), "-o", cls.library_path]
        build = subprocess.run(command, capture_output=True, text=True)
        if build.returncode != 0:
            shutil.rmtree(Path(cls.library_path).parent, ignore_errors=True)
            # The compiler exists (it was just found on PATH), so a non-zero build is
            # a defect in the translation unit or in this campaign's own contract.
            # Skipping here reported a broken catalog as "not applicable".
            raise AssertionError(
                "%s found on PATH but failed to compile %s (exit %s); a present "
                "compiler that cannot build the catalog is a failure, not a skip: %s"
                % (compiler, SOURCE, build.returncode,
                   build.stderr.strip()[:1000]))
        library = ctypes.CDLL(cls.library_path)
        catalog_ptr = ctypes.POINTER(DiagnosticCatalog)
        code_ptr = ctypes.POINTER(CatalogCode)
        u32 = c_uint32
        library.zarc_catalog_publish.restype = c_int
        library.zarc_catalog_publish.argtypes = [catalog_ptr, u32, u32, u32, u32]
        library.zarc_catalog_add.restype = c_int
        library.zarc_catalog_add.argtypes = [catalog_ptr, c_uint16, c_uint16,
                                             c_int, c_int, u32, u32, c_bool]
        library.zarc_catalog_map.restype = c_int
        library.zarc_catalog_map.argtypes = [catalog_ptr, u32, c_uint16, c_uint16, c_uint8]
        library.zarc_catalog_code.restype = c_int
        library.zarc_catalog_code.argtypes = [catalog_ptr, u32, code_ptr]
        library.zarc_catalog_available.restype = c_int
        library.zarc_catalog_available.argtypes = [catalog_ptr, c_uint16, c_uint16, c_bool]
        library.zarc_catalog_admit.restype = c_int
        library.zarc_catalog_admit.argtypes = [catalog_ptr, c_int, u32,
                                               c_uint16, c_uint16, ctypes.POINTER(u32)]
        library.zarc_catalog_supported.restype = c_bool
        library.zarc_catalog_supported.argtypes = [catalog_ptr, c_uint16, c_uint16]
        cls.library = library

        def release():
            # Windows locks a mapped DLL until its module handle is released;
            # this runs only after every contract check has finished calling in.
            if hasattr(ctypes, "windll"):
                free = ctypes.windll.kernel32.FreeLibrary
                free.argtypes = [ctypes.c_void_p]
                free(library._handle)
            shutil.rmtree(Path(cls.library_path).parent, ignore_errors=True)

        cls.addClassCleanup(release)

    def new_catalog(self):
        catalog = DiagnosticCatalog()
        ctypes.memset(ctypes.byref(catalog), 0, ctypes.sizeof(catalog))
        return catalog

    def publish(self, catalog, version=3):
        result = self.library.zarc_catalog_publish(ctypes.byref(catalog), version,
                                                   RESP_UNSUPPORTED, RESP_UNAVAILABLE,
                                                   RESP_DENIED)
        self.assertEqual(result, 0)  # ZARC_OK

    def prepare(self):
        catalog = self.new_catalog()
        self.publish(catalog)
        for service, identifier, semantics, session, role, response, read_only in (
                (0x22, 0xF190, DIAG_READ, DIAG_DEFAULT, 1, 0x62, True),
                (0x2E, 0x0100, DIAG_WRITE, DIAG_EXTENDED, 2, 0x6E, False),
                (0x31, 0x0201, DIAG_ROUTINE, DIAG_PROGRAMMING, 4, 0x71, False)):
            self.assertEqual(self.library.zarc_catalog_add(
                ctypes.byref(catalog), service, identifier, semantics, session,
                role, response, read_only), 0)
        return catalog

    def admit(self, catalog, session, role, service, identifier):
        response = c_uint32(0xDEAD)
        result = self.library.zarc_catalog_admit(ctypes.byref(catalog), session, role,
                                                 service, identifier, ctypes.byref(response))
        return result, response.value

    def test_publication_installs_distinct_configured_responses_once(self):
        catalog = self.new_catalog()
        publish = self.library.zarc_catalog_publish
        # A zero version and non-distinct configured codes are invalid.
        self.assertEqual(publish(ctypes.byref(catalog), 0, 1, 2, 3), 1)  # ZARC_INVALID
        self.assertEqual(publish(ctypes.byref(catalog), 1, 0, 2, 3), 1)
        self.assertEqual(publish(ctypes.byref(catalog), 1, 1, 1, 3), 1)
        self.assertEqual(publish(ctypes.byref(catalog), 1, 1, 2, 2), 1)
        self.assertEqual(publish(ctypes.byref(catalog), 7,
                                 RESP_UNSUPPORTED, RESP_UNAVAILABLE, RESP_DENIED), 0)
        self.assertEqual(catalog.version, 7)
        # A published catalog is never republished under a new version.
        self.assertEqual(publish(ctypes.byref(catalog), 8,
                                 RESP_UNSUPPORTED, RESP_UNAVAILABLE, RESP_DENIED), 5)
        # Nothing is admissible before the catalog has a version.
        cold = self.new_catalog()
        self.assertEqual(self.library.zarc_catalog_add(
            ctypes.byref(cold), 0x22, 0xF190, DIAG_READ, DIAG_DEFAULT, 1, 0x62, True),
            6)  # ZARC_UNAVAILABLE

    def test_entry_allocation_refuses_duplicates_and_capacity_overrun(self):
        catalog = self.prepare()
        add = self.library.zarc_catalog_add
        byref = ctypes.byref(catalog)
        self.assertEqual(add(byref, 0, 1, DIAG_READ, DIAG_DEFAULT, 1, 1, True), 1)
        self.assertEqual(add(byref, 0x22, 0, DIAG_READ, DIAG_DEFAULT, 1, 1, True), 1)
        self.assertEqual(add(byref, 0x22, 1, 9, DIAG_DEFAULT, 1, 1, True), 1)
        self.assertEqual(add(byref, 0x22, 1, DIAG_READ, 9, 1, 1, True), 1)
        self.assertEqual(add(byref, 0x22, 1, DIAG_READ, DIAG_DEFAULT, 0, 1, True), 1)
        self.assertEqual(add(byref, 0x22, 1, DIAG_READ, DIAG_DEFAULT, 1, 0, True), 1)
        # A read-only entry cannot carry an effect.
        self.assertEqual(add(byref, 0x22, 1, DIAG_WRITE, DIAG_DEFAULT, 1, 1, True), 1)
        # The same service/identifier pair appears once and is counted.
        refusals = catalog.refusals
        self.assertEqual(add(byref, 0x22, 0xF190, DIAG_READ, DIAG_DEFAULT, 1, 0x62, True), 5)
        self.assertEqual(catalog.refusals, refusals + 1)
        for identifier in range(0xF191, 0xF196):
            self.assertEqual(add(byref, 0x22, identifier, DIAG_READ, DIAG_DEFAULT,
                                 1, 0x62, True), 0)
        self.assertEqual(catalog.count, 8)
        self.assertEqual(add(byref, 0x22, 0xF196, DIAG_READ, DIAG_DEFAULT, 1, 0x62, True), 7)
        self.assertTrue(self.library.zarc_catalog_supported(byref, 0x22, 0xF190))
        self.assertFalse(self.library.zarc_catalog_supported(byref, 0x22, 0xF1FF))

    def test_admission_always_publishes_an_outcome_code(self):
        catalog = self.prepare()
        # Authorized read in the default session carries its positive response.
        result, response = self.admit(catalog, DIAG_DEFAULT, 1, 0x22, 0xF190)
        self.assertEqual((result, response), (0, 0x62))
        # An unknown identifier is unsupported with the configured code.
        result, response = self.admit(catalog, DIAG_DEFAULT, 1, 0x22, 0xF1FF)
        self.assertEqual((result, response), (8, RESP_UNSUPPORTED))  # ZARC_UNKNOWN
        # A write needs both the extended session and the writing role.
        self.assertEqual(self.admit(catalog, DIAG_DEFAULT, 2, 0x2E, 0x0100),
                         (3, RESP_DENIED))  # ZARC_DENIED
        self.assertEqual(self.admit(catalog, DIAG_EXTENDED, 1, 0x2E, 0x0100),
                         (3, RESP_DENIED))
        self.assertEqual(self.admit(catalog, DIAG_EXTENDED, 2, 0x2E, 0x0100), (0, 0x6E))
        self.assertEqual(catalog.denials, 2)
        # A present but unavailable service answers with the unavailable code.
        self.assertEqual(self.library.zarc_catalog_available(
            ctypes.byref(catalog), 0x31, 0x0201, False), 0)
        self.assertEqual(self.admit(catalog, DIAG_PROGRAMMING, 4, 0x31, 0x0201),
                         (6, RESP_UNAVAILABLE))  # ZARC_UNAVAILABLE
        self.assertEqual(self.library.zarc_catalog_available(
            ctypes.byref(catalog), 0x31, 0x0201, True), 0)
        self.assertEqual(self.admit(catalog, DIAG_PROGRAMMING, 4, 0x31, 0x0201), (0, 0x71))
        # Availability never applies to an unpublished pair.
        self.assertEqual(self.library.zarc_catalog_available(
            ctypes.byref(catalog), 0x31, 0x9999, False), 6)

    def test_codes_map_only_onto_published_entries(self):
        catalog = self.prepare()
        mapping = self.library.zarc_catalog_map
        byref = ctypes.byref(catalog)
        self.assertEqual(mapping(byref, 0, 0x22, 0xF190, 1), 1)
        self.assertEqual(mapping(byref, 1, 0x22, 0xF190, 0), 1)
        # A code cannot point at a service the catalog does not publish.
        self.assertEqual(mapping(byref, 1, 0x22, 0xF1FF, 1), 6)
        self.assertEqual(mapping(byref, 0x0A1234, 0x22, 0xF190, 5), 0)
        # One DTC maps once.
        self.assertEqual(mapping(byref, 0x0A1234, 0x2E, 0x0100, 6), 5)
        code = CatalogCode()
        self.assertEqual(self.library.zarc_catalog_code(byref, 0x0A1234, ctypes.byref(code)), 0)
        self.assertEqual((code.dtc, code.service, code.identifier, code.failure),
                         (0x0A1234, 0x22, 0xF190, 5))
        self.assertEqual(self.library.zarc_catalog_code(byref, 0x0A9999, ctypes.byref(code)), 6)
        # The DTC inventory is bounded and refuses the overrun.
        for dtc in range(2, 7):
            self.assertEqual(mapping(byref, dtc, 0x22, 0xF190, 1), 0)
        self.assertEqual(catalog.code_count, 6)
        self.assertEqual(mapping(byref, 7, 0x22, 0xF190, 1), 7)  # ZARC_FULL

    def test_restart_reinstalls_identical_admitted_data(self):
        """A restart rebuilds the catalog from the same published data.

        The catalog is configuration data, so restarting the runtime must
        observe identical admission outcomes; no durable storage is claimed.
        """
        catalog = self.prepare()
        self.assertEqual(self.library.zarc_catalog_map(
            ctypes.byref(catalog), 0x0A1234, 0x22, 0xF190, 5), 0)
        before = [(self.admit(catalog, session, role, service, identifier))
                  for session, role, service, identifier in (
                      (DIAG_DEFAULT, 1, 0x22, 0xF190),
                      (DIAG_DEFAULT, 2, 0x2E, 0x0100),
                      (DIAG_EXTENDED, 2, 0x2E, 0x0100),
                      (DIAG_PROGRAMMING, 4, 0x31, 0x0201),
                      (DIAG_DEFAULT, 1, 0x22, 0xF1FF))]
        restarted = self.new_catalog()
        self.publish(restarted, version=catalog.version)
        for index in range(catalog.count):
            entry = catalog.entries[index]
            self.assertEqual(self.library.zarc_catalog_add(
                ctypes.byref(restarted), entry.service, entry.identifier,
                entry.semantics, entry.session, entry.role_mask, entry.response,
                entry.read_only), 0)
        self.assertEqual(self.library.zarc_catalog_map(
            ctypes.byref(restarted), 0x0A1234, 0x22, 0xF190, 5), 0)
        after = [(self.admit(restarted, session, role, service, identifier))
                 for session, role, service, identifier in (
                     (DIAG_DEFAULT, 1, 0x22, 0xF190),
                     (DIAG_DEFAULT, 2, 0x2E, 0x0100),
                     (DIAG_EXTENDED, 2, 0x2E, 0x0100),
                     (DIAG_PROGRAMMING, 4, 0x31, 0x0201),
                     (DIAG_DEFAULT, 1, 0x22, 0xF1FF))]
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()