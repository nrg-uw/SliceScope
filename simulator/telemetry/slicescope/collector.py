""" 
Collector module for telemetry data. 
Collects telemetry data from INT reports and processes it.
"""

from simulator.telemetry.deltaint import SliceDeltaINTCollector


class SlicescopeCollector(SliceDeltaINTCollector):
    def __init__(self, env, slices, slice_slas_df):
        super().__init__(env, slices, slice_slas_df, logger_name="SSCOL")
