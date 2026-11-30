from ScopeFoundry import HardwareComponent
import numpy as np
import PyDAQmx
from PyDAQmx import Task
from PyDAQmx.DAQmxFunctions import DAQmxCfgSampClkTiming, DAQmxCfgDigEdgeStartTrig

class NIHW(HardwareComponent):

    INTERNAL_CLOCK   = 100 * 1e6
    LASER_VOLTAGE    = 3.0
    AO_SAMPLE_RATE_INITIAL = 100000

    def setup(self):
        self.settings.New('rise_time', dtype=float, spinbox_step=0.01,
                          spinbox_decimals=4, initial=25.0, unit='ms',
                          reread_from_hardware_after_write=True, vmin=0, vmax=100)
        self.settings.New('fall_time', dtype=float, spinbox_step=0.01,
                          spinbox_decimals=4, initial=15.0, unit='ms',
                          reread_from_hardware_after_write=True, vmin=0, vmax=100)
        self.settings.New('delay', dtype=float, spinbox_step=0.1,
                          spinbox_decimals=4, initial=8.0, unit='ms',
                          reread_from_hardware_after_write=True, vmin=0, vmax=100)
        self.settings.New('v_min', dtype=float, spinbox_step=0.1,
                          spinbox_decimals=4, initial=3.4, unit='v',
                          reread_from_hardware_after_write=True, vmin=0, vmax=10)
        self.settings.New('v_max', dtype=float, spinbox_step=0.1,
                          spinbox_decimals=4, initial=5.3, unit='v',
                          reread_from_hardware_after_write=True, vmin=0, vmax=10)

        self.add_operation('StartDAQ', self.start_daq)
        self.add_operation('StopDAQ',  self.stop_daq)

    def connect(self):
        self.read_from_hardware()

    def start_daq(self, calibration_mode=False, voltage=0.0):
        # timing 
        rise_time  = self.settings['rise_time'] * 1e-3   
        fall_time  = self.settings['fall_time'] * 1e-3
        frame_time = rise_time + fall_time

        divider        = int(round(self.INTERNAL_CLOCK / self.AO_SAMPLE_RATE_INITIAL / 5)) * 5
        ao_sample_rate = self.INTERNAL_CLOCK / divider
        ao_num_samples = int(round(frame_time * ao_sample_rate))

        frame_rate = ao_sample_rate / ao_num_samples
        new_rise = 1/frame_rate - fall_time
        self.settings['rise_time'] = new_rise *1e3
        
        # sample boundaries
        #n_delay = int(round(delay     * ao_sample_rate))
        n_rise  = int(round(new_rise * ao_sample_rate))
        n_fall  = ao_num_samples - n_rise   

        # ── AO0 – laser ─────────────────────────────────────────────────────
        # HIGH during delay + rise, LOW during fall
        ao0_wave = np.zeros(ao_num_samples, dtype=np.float64)
        #ao0_wave[0 : n_rise] = self.LASER_VOLTAGE

        # ── AO1 – tunable lens ──────────────────────────────────────────────
        # LOW during delay, ramp UP during rise, ramp DOWN (symmetric) during fall
        ao1_wave = np.zeros(ao_num_samples, dtype=np.float64)
        ao1_wave = np.zeros(ao_num_samples, dtype=np.float64)
        if calibration_mode:
            ao1_wave[:] = voltage
        else:
            ao1_wave[0 : n_rise] = np.linspace(self.settings['v_min'], self.settings['v_max'], n_rise, endpoint=False)
            ao1_wave[n_rise : n_rise + n_fall] = np.linspace(self.settings['v_max'], self.settings['v_min'], n_fall, endpoint=True)

        ao_data = np.concatenate([ao0_wave, ao1_wave])



        #  AO task 
        self.ao_task = Task()
        self.ao_task.CreateAOVoltageChan("/Dev1/ao0", "",
                                         0.0, 5.0, PyDAQmx.DAQmx_Val_Volts, None)
        self.ao_task.CreateAOVoltageChan("/Dev1/ao1", "",
                                         0.0, 10.0, PyDAQmx.DAQmx_Val_Volts, None)

        DAQmxCfgSampClkTiming(self.ao_task.taskHandle, None, ao_sample_rate,
                               PyDAQmx.DAQmx_Val_Rising,
                               PyDAQmx.DAQmx_Val_ContSamps, ao_num_samples)

        self.ao_task.WriteAnalogF64(ao_num_samples, False, 10.0,
                                    PyDAQmx.DAQmx_Val_GroupByChannel,
                                    ao_data, None, None)

        #  Counter task 
        self.ctr_task = Task()
        self.ctr_task.CreateCOPulseChanFreq("/Dev1/ctr1", "",
                                             PyDAQmx.DAQmx_Val_Hz,
                                             PyDAQmx.DAQmx_Val_Low,
                                             0.0, frame_rate, 0.01)
        self.ctr_task.CfgImplicitTiming(PyDAQmx.DAQmx_Val_ContSamps, 1000)

        # AO starts on the first rising edge of the counter output
        DAQmxCfgDigEdgeStartTrig(self.ao_task.taskHandle,
                                  "/Dev1/Ctr1InternalOutput",
                                  PyDAQmx.DAQmx_Val_Rising)

        # counter starts first, then triggers the AO
        self.ctr_task.StartTask()
        self.ao_task.StartTask()

    def stop_daq(self):
        self.ao_task.StopTask()
        self.ctr_task.StopTask()

    def disconnect(self):
        if hasattr(self, 'ao_task'):
            self.ao_task.StopTask()
            self.ao_task.ClearTask()
        if hasattr(self, 'ctr_task'):
            self.ctr_task.StopTask()
            self.ctr_task.ClearTask()
        for lq in self.settings.as_list():
            lq.hardware_read_func = None
            lq.hardware_set_func  = None