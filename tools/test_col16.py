import hid
import ctypes

def test_last_column():
    VID = 0x1209
    PID = 0x5552
    handle = hid.device()
    try:
        handle.open(VID, PID)
    except:
        print("Teclado nao encontrado.")
        return
        
    num_rows = 6
    num_cols = 17
    REPORT_SIZE = 1 + (num_rows * num_cols * 3)
    buffer = (ctypes.c_ubyte * REPORT_SIZE)()
    buffer[0] = 8 # REPORT_ID
    
    # Preencher tudo com 0
    for i in range(1, REPORT_SIZE):
        buffer[i] = 0
        
    # Acender apenas a COLUNA 16 da LINHA 0
    # offset = 0
    # Green = buffer[1 + 16]
    # Red = buffer[1 + 17 + 16]
    # Blue = buffer[1 + 34 + 16]
    buffer[1 + 16] = 255
    buffer[1 + 17 + 16] = 255
    buffer[1 + 34 + 16] = 255
    
    try:
        handle.send_feature_report(buffer)
        print("Comando enviado! Verifique se a ultima coluna da primeira fileira acendeu (Branco).")
    except Exception as e:
        print("Falha:", e)

if __name__ == '__main__':
    test_last_column()
