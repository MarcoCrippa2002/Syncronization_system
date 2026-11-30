from ScopeFoundry import BaseMicroscopeApp

def add_path(path):
    import sys
    import os
    # add path to ospath list, assuming that the path is in a sybling folder
    from os.path import dirname
    sys.path.append(os.path.abspath(os.path.join(dirname(dirname(__file__)),path)))

class SyncApp(BaseMicroscopeApp):
    
    name = 'SyncApp'
    
    def setup(self):
        
        print("Adding Camera Hardware Components")                                                                                                                                                                            
        add_path('Hamamatsu_ScopeFoundry')
        from CameraHardware import HamamatsuHardware
        self.add_hardware(HamamatsuHardware(self))
        
        print("Adding NI Hardware Components")
        add_path('NI_ScopeFoundry')
        from ni_hardware  import NIHW
        self.add_hardware(NIHW(self))
        
        from SyncMeasurement import Sync
        self.add_measurement(Sync(self))
        
        print("Adding measurement components")
        

if __name__ == '__main__':
    
    import sys
    app = SyncApp(sys.argv)
    sys.exit(app.exec_())

    