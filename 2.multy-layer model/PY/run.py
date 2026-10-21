# simulate the frame with brace under seismic waves

brace_types = ['brb', 'csc', 'tsc', 'lpsc', 'bflp']
waves_dir = 'path/to/seismic/waves'

for brace in brace_types:
    for wave in os.listdir(waves_dir):
        wave_path = os.path.join(waves_dir, wave)
        # use TCL script to simulate the wave
        # plot the results including max drift, res drift and hysteresis curve of one brace in floor 1
        print(f"Simulating {brace} brace under {wave} wave finished")