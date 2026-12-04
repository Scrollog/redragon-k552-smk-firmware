import hid
import ctypes

def test_last_column():
    VID = 0x1209
    PID = 0x5552
    handle = hid.device()
    try:
        handle.open(VID, PID)
    except:
        print("Keyboard not found.")
        return
        
    num_rows = 6
    num_cols = 17
    REPORT_SIZE = 1 + (num_rows * num_cols * 3)
    buffer = (ctypes.c_ubyte * REPORT_SIZE)()
    buffer[0] = 8 # REPORT_ID
    
    # Fill everything with 0
    for i in range(1, REPORT_SIZE):
        buffer[i] = 0
        
    # Light only COLUMN 16 of ROW 0
    # offset = 0
    # Green = buffer[1 + 16]
    # Red = buffer[1 + 17 + 16]
    # Blue = buffer[1 + 34 + 16]
    buffer[1 + 16] = 255
    buffer[1 + 17 + 16] = 255
    buffer[1 + 34 + 16] = 255
    
    try:
        handle.send_feature_report(buffer)
        print("Command sent! Check that the last column of the first row lit up (white).")
    except Exception as e:
        print("Failed:", e)

if __name__ == '__main__':
    test_last_column()
