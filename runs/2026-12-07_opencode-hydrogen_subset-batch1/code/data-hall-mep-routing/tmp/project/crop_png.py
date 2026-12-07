import struct, zlib, numpy as np

def read_png_rgba(path):
    with open(path, 'rb') as f:
        data = f.read()
    pos = 8
    idat = bytearray()
    w = h = ct = 0
    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos+4])[0]
        ctype = data[pos+4:pos+8]
        chunk = data[pos+8:pos+8+length]
        pos += 12 + length
        if ctype == b'IHDR':
            w, h, bd, ct, *_ = struct.unpack('>IIBBBBB', chunk)
        elif ctype == b'IDAT':
            idat.extend(chunk)
        elif ctype == b'IEND':
            break
    raw = zlib.decompress(bytes(idat))
    bpp = 4
    stride = w * bpp
    arr = np.zeros((h, stride), dtype=np.uint8)
    raw_u8 = np.frombuffer(raw, dtype=np.uint8)
    # fast python row loop with numpy slices for filter 0/1/2
    idx = 0
    for y in range(h):
        ftype = raw_u8[idx]; idx += 1
        row = raw_u8[idx:idx+stride].copy(); idx += stride
        if ftype == 1:
            for i in range(bpp, stride): row[i] = (int(row[i]) + int(row[i-bpp])) & 0xff
        elif ftype == 2:
            row = (row.astype(np.uint16) + arr[y-1].astype(np.uint16)) & 0xff
        elif ftype == 3:
            prev = arr[y-1]
            for i in range(stride):
                a = int(row[i-bpp]) if i >= bpp else 0
                row[i] = (int(row[i]) + ((a + int(prev[i])) >> 1)) & 0xff
        elif ftype == 4:
            prev = arr[y-1]
            for i in range(stride):
                a = int(row[i-bpp]) if i >= bpp else 0
                b = int(prev[i])
                c = int(prev[i-bpp]) if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p-a), abs(p-b), abs(p-c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (int(row[i]) + pr) & 0xff
        arr[y] = row
    return arr.reshape((h, w, 4))

def write_png_rgba(path, img):
    h, w, _ = img.shape
    raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))
    def chunk(ct, data):
        return struct.pack('>I', len(data)) + ct + data + struct.pack('>I', zlib.crc32(ct + data) & 0xffffffff)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw, 6)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', idat) + chunk(b'IEND', b''))

if __name__ == '__main__':
    base = '/app/files/dc_model__hall_seed000_d000__mep_routing/input'
    # A-101 plan crop: x 320..920, y 120..560
    img = read_png_rgba(f'{base}/A-101.png')
    write_png_rgba('/tmp/project/crop_A101_plan.png', img[120:550, 320:920])
    # A-601 tables crop
    img601 = read_png_rgba(f'{base}/A-601.png')
    write_png_rgba('/tmp/project/crop_A601_sched.png', img601[70:580, 150:1370])
    # F-101 plan crop
    imgf = read_png_rgba(f'{base}/F-101.png')
    write_png_rgba('/tmp/project/crop_F101_plan.png', imgf[120:760, 200:1010])
    # F-101 right side (detail + coverage check)
    write_png_rgba('/tmp/project/crop_F101_right.png', imgf[280:760, 1020:1380])
    # E-101 plan crop
    imge = read_png_rgba(f'{base}/E-101.png')
    write_png_rgba('/tmp/project/crop_E101_plan.png', imge[120:760, 200:1010])
    # M-101 plan crop
    imgm = read_png_rgba(f'{base}/M-101.png')
    write_png_rgba('/tmp/project/crop_M101_plan.png', imgm[120:760, 200:1010])
    print('done')
