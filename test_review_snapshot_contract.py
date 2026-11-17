"""Stored remap profiles must never invent missing physical fields."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from remap_snapshot_1d import write_snapshot, profile_from_snapshot, snapshot_exists

def fields():
    return {'r':np.array([.1,.2]),'p':np.array([120000.,110000.]),
            'T':np.array([320.,310.]),'U_mag':np.array([20.,10.]),
            'rho.air':np.array([1.2,1.1]),'rho.c4':np.array([100.,50.]),
            'alpha.c4':np.array([.1,0.])}

class SnapshotContractTests(unittest.TestCase):
    def test_missing_phase_fields_rejected_before_write(self):
        for name in fields():
            with self.subTest(name=name),tempfile.TemporaryDirectory() as root:
                arrays=fields();del arrays[name]
                with self.assertRaises(ValueError):write_snapshot(root,arrays,physical_time=.1)
                self.assertFalse(snapshot_exists(root))

    def test_profile_cannot_fabricate_missing_phase_fields(self):
        for name in ('rho.air','rho.c4','alpha.c4'):
            with self.subTest(name=name):
                arrays=fields();del arrays[name]
                with self.assertRaises(ValueError):profile_from_snapshot(arrays)

    def test_writer_does_not_publish_invalid_time(self):
        for t in (float('nan'),float('inf'),-.1):
            with self.subTest(t=t),tempfile.TemporaryDirectory() as root:
                with self.assertRaises(ValueError):write_snapshot(root,fields(),physical_time=t)
                self.assertFalse(snapshot_exists(root))

    def test_nonfinite_fields_rejected_without_publishing(self):
        for name in fields():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root:
                arrays=fields();arrays[name][0]=float('nan')
                with self.assertRaises(ValueError):write_snapshot(root,arrays,physical_time=.1)
                with self.assertRaises(ValueError):profile_from_snapshot(arrays)
                self.assertFalse(snapshot_exists(root))

    def test_valid_profile_preserves_every_value(self):
        original=fields();converted=profile_from_snapshot(original)
        for key in original:np.testing.assert_array_equal(converted[key],original[key])

if __name__=='__main__':unittest.main()
