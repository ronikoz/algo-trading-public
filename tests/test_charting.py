import unittest

import numpy as np
import pandas as pd

from src.bot.charting import generate_ta_chart


class TestCharting(unittest.TestCase):
    def test_generate_chart(self):
        dates = pd.date_range(end=pd.Timestamp.today(), periods=260)
        close = np.linspace(100, 140, 260)
        df = pd.DataFrame({"Close": close}, index=dates)
        buffer = generate_ta_chart(df, "TEST", range_key="6m")
        self.assertGreater(len(buffer.getvalue()), 1000)


if __name__ == "__main__":
    unittest.main()
