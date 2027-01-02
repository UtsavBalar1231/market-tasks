import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'research'))
import check_inputs


class Inventory(unittest.TestCase):
    def test_inventory_flags_gaps_without_assuming_a_holiday(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'prices' / '2024'
            folder.mkdir(parents=True)
            (folder / '2024-07-08.csv').write_bytes(b'prices')
            (folder / '2024-07-09.csv.part').write_bytes(b'partial')
            a = dt.date(2024, 7, 8)
            b = dt.date(2024, 7, 9)
            info = check_inputs.inventory(root, a, b)
            self.assertEqual(info['missing_delivery'], [a])
            self.assertEqual(info['weekdays_to_verify'], [b])
            self.assertEqual(len(info['sha256']), 1)
            self.assertIn("prices/2024/2024-07-08.csv", info["sha256"])

    def test_queue_uses_prior_turnover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            values = np.arange(251)
            np.savez(root / 'panel.npz', days=np.array(['2001-05-01','2001-05-02'], 'datetime64[D]'),
                     names=values.astype(str), value=np.stack([values, values[::-1]]))
            (root / 'adjustments.csv').write_text(
                'company,date,why\n0,2001-05-02,unexplained jump\n'
                '250,2001-05-02,unexplained jump\n' +
                ''.join(f'{i},2001-05-02,inferred\n' for i in range(40)))
            rows = check_inputs.queue(root)
            self.assertEqual(len(rows), 31)
            self.assertEqual(rows[-1]['company'], '250')

    def test_compare_preserves_failures_and_refuses_missing_rows(self):
        import scenarios
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            header = ','.join(scenarios.KEY) + ',statistical_pass\n'
            for loss in scenarios.LOSSES:
                (root / loss).mkdir()
                (root / loss / 'results.csv').write_text(header + f'test,top,10,1,none,{loss=="0"}\n')
            scenarios.compare(root)
            self.assertIn('False,True,False,True', (root / 'sensitivity.csv').read_text())
            (root / '1/results.csv').write_text(header)
            with self.assertRaises(ValueError):
                scenarios.compare(root)
