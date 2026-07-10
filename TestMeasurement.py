from ScopeFoundry import Measurement
from ScopeFoundry.helper_funcs import sibling_path, load_qt_ui_file
from ScopeFoundry import h5_io
import pyqtgraph as pg
import numpy as np
import os
import time
        


class Test_Measurement(Measurement):
        
    def setup(self):
        
        "..."

        self.ui_filename = sibling_path(__file__, "form_with_sync.ui")
        
    
        self.ui = load_qt_ui_file(self.ui_filename)
        self.settings.New('save_h5', dtype=bool, initial=False )
        self.settings.New('refresh_period', dtype=float, unit='s', spinbox_decimals = 4, initial=0.04, vmin = 0)
        self.settings.New('auto_range', dtype=bool, initial=True )
        self.settings.New('auto_levels', dtype=bool, initial=True )
        self.settings.New('level_min', dtype=int, initial=60 )
        self.settings.New('level_max', dtype=int, initial=150 )
        self.settings.New('syncronize', dtype=bool, initial=False)
        self.camera = self.app.hardware['HamamatsuHardware']
        self.ni = self.app.hardware['NIHW']
        
        
    def setup_figure(self):
        """
        Runs once during App initialization, after setup()
        This is the place to make all graphical interface initializations,
        build plots, etc.
        """
                
        # connect ui widgets to measurement/hardware settings or functions
        self.ui.start_pushButton.clicked.connect(self.start)
        self.ui.interrupt_pushButton.clicked.connect(self.interrupt)
        self.settings.save_h5.connect_to_widget(self.ui.save_h5_checkBox)
        self.settings.syncronize.connect_to_widget(self.ui.sync_checkBox) 
    
        # connect ui widgets of live settings
        self.settings.auto_levels.connect_to_widget(self.ui.autoLevels_checkBox)
        self.settings.auto_range.connect_to_widget(self.ui.autoRange_checkBox)
        self.settings.level_min.connect_to_widget(self.ui.min_doubleSpinBox) 
        self.settings.level_max.connect_to_widget(self.ui.max_doubleSpinBox)
        
      
        # Set up pyqtgraph graph_layout in the UI
        self.imv = pg.ImageView()
        self.ui.plot_groupBox.layout().addWidget(self.imv)
        
        
    def update_display(self):
        """
        Displays the numpy array called self.image.  
        This function runs repeatedly and automatically during the measurement run,
        its update frequency is defined by self.display_update_period.
        """
        
        self.display_update_period = self.settings['refresh_period'] 
        
        # length = self.camera.hamamatsu.number_image_buffers
        length = self.camera.number_frames.val
        if hasattr(self, 'frame_index'):
            self.settings['progress'] = (self.frame_index +1) * 100/length 
        
        if hasattr(self, 'image'):
            self.imv.setImage(self.image,
                                autoLevels = self.settings.auto_levels.val,
                                autoRange = self.settings.auto_range.val,
                                levelMode = 'mono'
                                )
            
            if self.settings['auto_levels']:
                lmin,lmax = self.imv.getHistogramWidget().getLevels()
                self.settings['level_min'] = lmin
                self.settings['level_max'] = lmax
            else:
                self.imv.setLevels( min= self.settings['level_min'],
                                    max= self.settings['level_max'])
            
            
             
    def run(self):
        self.camera.hamamatsu.setPropertyValue("sensor_mode", 12) #sets the sensor mode to PROGRESSIVE (lightsheet)
        
        self.frame_index = -1
        self.eff_subarrayh = int(self.camera.subarrayh.val/self.camera.binning.val)
        self.eff_subarrayv = int(self.camera.subarrayv.val/self.camera.binning.val)
        
        self.camera.read_from_hardware()

        exp = self.camera.hamamatsu.getPropertyValue("exposure_time")[0]
        fr  = self.camera.hamamatsu.getPropertyValue("internal_frame_rate")[0]
        print(f"read_from_hardware - exposure: {exp*1e3:.3f} ms, frame_rate: {fr:.2f} Hz")
        prop_attr = self.camera.hamamatsu.getPropertyAttribute("internal_frame_rate")
        print(f"frame_rate min: {prop_attr.valuemin}, max: {prop_attr.valuemax}")
        self.camera.settings['trigger_source'] = 'internal'
        #print(self.camera.hamamatsu.getPropertyRW("trigger_delay"))
        attr = self.camera.hamamatsu.getPropertyAttribute("trigger_delay")
        print(f"trigger_delay min: {attr.valuemin}, max: {attr.valuemax}")

        if self.settings.syncronize.val:

            rise_time_s = self.ni.settings.rise_time.val * 1e-3
            fall_time_s = self.ni.settings.fall_time.val * 1e-3
            delay_s     = self.ni.settings.delay.val     * 1e-3
            vsize       = self.eff_subarrayv

            self.camera.hamamatsu.setPropertyValue("trigger_delay", delay_s)

            exp = self.camera.hamamatsu.getPropertyValue("exposure_time")[0]
            print(f"exposure: {exp*1e3:.3f} ms")

            # 1. Set line_interval
            line_interval = (rise_time_s) / (vsize) 
            print(f"line_interval found: {line_interval*1e6:.5f} µs")
            print(f"line_interval before set: {self.camera.hamamatsu.getPropertyValue('internal_line_interval')[0]*1e6:.3f} µs")
            self.camera.hamamatsu.setPropertyValue("internal_line_interval", line_interval)
            print(f"line_interval after set:  {self.camera.hamamatsu.getPropertyValue('internal_line_interval')[0]*1e6:.3f} µs")

            exp = self.camera.hamamatsu.getPropertyValue("exposure_time")[0]
            print(f"exposure: {exp*1e3:.3f} ms")

            # 2. Verify that Frame_rate_NI is between the limits of internal frame rate
            frame_rate_NI = 1.0 / (rise_time_s + fall_time_s)
            fr_min = self.camera.hamamatsu.getPropertyAttribute("internal_frame_rate").valuemin
            fr_max = self.camera.hamamatsu.getPropertyAttribute("internal_frame_rate").valuemax

            print(f"frame_rate NI: {frame_rate_NI:.3f} Hz")
            frame_rate_current = self.camera.hamamatsu.getPropertyValue("internal_frame_rate")[0]
            print(f"frame_rate actual: {frame_rate_current:.2f} Hz")
            print(f"camera limits: {fr_min:.3f} - {fr_max:.3f} Hz")

            if frame_rate_NI > fr_max or frame_rate_NI < fr_min:
                self.log.error(f"frame_rate NI {frame_rate_NI:.2f} Hz, out camera limits!")
                return

            # 3. Set external trigger and start
            self.camera.hamamatsu.setPropertyValue("trigger_source", 2)
            self.camera.hamamatsu.startAcquisition()
            self.ni.start_daq()
            #print(f"=== put stroboscope at: {frame_rate_NI:.2f} Hz ({frame_rate_NI*60:.0f} BPM) ===")
            first_frame_to_be_saved = True

            
            while not self.interrupt_measurement_called:
                
                delay_s = self.ni.settings.delay.val * 1e-3
                self.camera.hamamatsu.setPropertyValue("trigger_delay", delay_s)
                [frame, dims] = self.camera.hamamatsu.getLastFrame()        
                self.np_data = frame.getData()
                self.image = np.reshape(self.np_data,(self.eff_subarrayv, self.eff_subarrayh))
                print(f"frame acquisiti: {self.camera.hamamatsu.buffer_index}")  
                                 
                if self.settings['save_h5']:
                    
                    if first_frame_to_be_saved:
                        self.initH5()
                        first_frame_to_be_saved = False #at next cycle, we don't do initH5 again (we have already created the file)
                    print("wait total acquisition...")
                    while True:
                        cur_buffer_index, cur_frame_number = self.camera.hamamatsu.getTransferInfo()
                        print(f"captured frames: {cur_frame_number}")
                        if cur_frame_number >= self.camera.number_frames.val:
                            break
                        if self.interrupt_measurement_called:
                            break
                    print("acquisition complete, start saving")

                    last_frame_index = self.camera.hamamatsu.buffer_index
                   
                    print("\n \n ******* \n \n Saving :D !\n \n *******")
                    j = 0
                    stalking_number = 0
                    remaining = False
                    while j < self.camera.number_frames.val: 
                        
                        self.get_and_save_Frame(j,last_frame_index)
                        last_frame_index = self.update_frame_index(last_frame_index)
                        
                        j+=1
                        
                        if not remaining:
                            # upgraded_last_frame_index = self.camera.hamamatsu.getTransferInfo()[0] # upgrades the transfer information
                            # The stalking_number represents the relative steps the camera has made in acquisition with respect to the saving.
                            stalking_number = stalking_number + self.camera.hamamatsu.backlog - 1
                                
                            if stalking_number + self.camera.hamamatsu.backlog > self.camera.hamamatsu.number_image_buffers: 
                                self.camera.hamamatsu.stopAcquisitionNotReleasing() #stop acquisition when we know that at next iteration, some images may be rewritten
                                remaining = True #if the buffer reach us, we execute the "while" without the "if not remaining" block.
                    
                        self.frame_index = j        

                    self.interrupt()
                    self.camera.hamamatsu.stopAcquisition()
                    self.ni.stop_daq()


            self.camera.hamamatsu.stopAcquisition()
            self.ni.stop_daq()
                
        else:
            self.camera.hamamatsu.startAcquisition()
            save = True
            
            while not self.interrupt_measurement_called:
                
                [frame, dims] = self.camera.hamamatsu.getLastFrame()        
                self.np_data = frame.getData()
                self.image = np.reshape(self.np_data,(self.eff_subarrayv, self.eff_subarrayh))
                
                                    
                if self.settings['save_h5']:
                    
                    if save:
                        self.initH5()
                        save = False #at next cycle, we don't do initH5 again (we have already created the file)
                    print("aspetto acquisizione completa...")
                    while True:
                        cur_buffer_index, cur_frame_number = self.camera.hamamatsu.getTransferInfo()
                        print(f"frame acquisiti: {cur_frame_number}")
                        if cur_frame_number >= self.camera.number_frames.val:
                            break
                        if self.interrupt_measurement_called:
                            break
                    print("acquisizione completa, inizio salvataggio")
                    
                    last_frame_index = self.camera.hamamatsu.buffer_index
                   
                    print("\n \n ******* \n \n Saving :D !\n \n *******")
                    j = 0
                    stalking_number = 0
                    remaining = False
                    while j < self.camera.number_frames.val: 
                        
                        self.get_and_save_Frame(j,last_frame_index)
                        last_frame_index = self.update_frame_index(last_frame_index)
                        
                        j+=1
                        
                        if not remaining:
                            # upgraded_last_frame_index = self.camera.hamamatsu.getTransferInfo()[0] # upgrades the transfer information
                            # The stalking_number represents the relative steps the camera has made in acquisition with respect to the saving.
                            stalking_number = stalking_number + self.camera.hamamatsu.backlog - 1
                                
                            if stalking_number + self.camera.hamamatsu.backlog > self.camera.hamamatsu.number_image_buffers: 
                                self.camera.hamamatsu.stopAcquisitionNotReleasing() #stop acquisition when we know that at next iteration, some images may be rewritten
                                remaining = True #if the buffer reach us, we execute the "while" without the "if not remaining" block.
                    
                        self.frame_index = j   

                    self.camera.hamamatsu.stopAcquisition()
                    self.interrupt()   
        
        self.camera.hamamatsu.stopAcquisition()

        if self.settings['save_h5']:
            self.h5file.close() # close h5 file  
        self.settings['save_h5'] = False


    def create_saving_directory(self):
        if not os.path.isdir(self.app.settings['save_dir']):
            os.makedirs(self.app.settings['save_dir'])
        
    
    def initH5(self):
        """
        Initialization operations for the h5 file.
        """
        self.create_saving_directory()
        
        # file name creation
        timestamp = time.strftime("%y%m%d_%H%M%S", time.localtime())
        sample = self.app.settings['sample']
        #sample_name = f'{timestamp}_{self.name}_{sample}.h5'
        if sample == '':
            sample_name = '_'.join([timestamp, self.name])
        else:
            sample_name = '_'.join([timestamp, self.name, sample])
        fname = os.path.join(self.app.settings['save_dir'], sample_name + '.h5')
        
        # file creation
        self.h5file = h5_io.h5_base_file(app=self.app, measurement=self, fname = fname)
        self.h5_group = h5_io.h5_create_measurement_group(measurement=self, h5group=self.h5file)
        
        
        img_size = self.image.shape
        length = self.camera.hamamatsu.number_image_buffers
        self.image_h5 = self.h5_group.create_dataset( name  = 't0/c0/image', 
                                                      shape = ( length, img_size[0], img_size[1]),
                                                      dtype = self.image.dtype, chunks = (1, self.eff_subarrayv, self.eff_subarrayh)
                                                      )
        
        self.image_h5.dims[0].label = "z"
        self.image_h5.dims[1].label = "y"
        self.image_h5.dims[2].label = "x"
        
        #self.image_h5.attrs['element_size_um'] =  [self.settings['zsampling'], self.settings['ysampling'], self.settings['xsampling']]
        self.image_h5.attrs['element_size_um'] =  [1,1,1] # required for compatibility with imageJ
        

   
    def get_and_save_Frame(self, saveindex, lastframeindex):
        """
        Get the data at the lastframeindex, and 
        save the reshaped data into an h5 file.
        saveindex is an index representing the position of the saved image
        in the h5 file. 
        Update the progress bar.
        """
           
        frame = self.camera.hamamatsu.getRequiredFrame(lastframeindex)[0]
        self.np_data = frame.getData()
        self.image = np.reshape(self.np_data,(self.eff_subarrayv, self.eff_subarrayh))
        self.image_h5[saveindex,:,:] = self.image # saving to the h5 dataset
        self.h5file.flush() # maybe is not necessary
        
    
    def update_frame_index(self, last_frame_index):
        """
        Update the index of the image to fetch from buffer. 
        If we reach the end of the buffer, we reset the index.
        """
        last_frame_index += 1
        
        if last_frame_index > self.camera.hamamatsu.number_image_buffers - 1: #if we reach the end of the buffer
            last_frame_index = 0 #reset
        
        return last_frame_index