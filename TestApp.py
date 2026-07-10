from ScopeFoundry import BaseMicroscopeApp

def add_path(path):
    import sys
    import os
    # add path to ospath list, assuming that the path is in a sybling folder
    from os.path import dirname
    sys.path.append(os.path.abspath(os.path.join(dirname(dirname(__file__)),path)))

class TestApp(BaseMicroscopeApp):
    
    name = 'TestApp'
    
    def setup(self):
        
        print("Adding Camera Hardware Components")                                                                                                                                                                            
        add_path('Hamamatsu_ScopeFoundry')
        from CameraHardware import HamamatsuHardware
        self.add_hardware(HamamatsuHardware(self))
        
        print("Adding NI Hardware Components")
        add_path('NI_ScopeFoundry')
        from ni_hardware import NIHW
        self.add_hardware(NIHW(self))
        
        from TestMeasurement import Test_Measurement
        self.add_measurement(Test_Measurement(self))
        
        print("Adding measurement components")
        

if __name__ == '__main__':
    
    import sys
    app = TestApp(sys.argv)
    sys.exit(app.exec_())

    