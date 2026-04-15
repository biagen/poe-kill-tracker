"""Generate a funny skull+sword kill tracker icon as .ico"""
import struct
import zlib
import os

def create_png(width, height, pixels):
    """Create a PNG file from RGBA pixel data."""
    def chunk(chunk_type, data):
        c = chunk_type + data
        crc = struct.pack('>I', zlib.crc32(c) & 0xFFFFFFFF)
        return struct.pack('>I', len(data)) + c + crc

    header = b'\x89PNG\r\n\x1a\n'
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA

    raw_data = b''
    for y in range(height):
        raw_data += b'\x00'  # filter none
        for x in range(width):
            idx = (y * width + x) * 4
            raw_data += bytes(pixels[idx:idx+4])

    compressed = zlib.compress(raw_data)

    return header + chunk(b'IHDR', ihdr) + chunk(b'IDAT', compressed) + chunk(b'IEND', b'')


def draw_icon():
    """Draw a 64x64 funny skull with crossed swords icon."""
    W = H = 64
    pixels = [0] * (W * H * 4)

    def put(x, y, r, g, b, a=255):
        if 0 <= x < W and 0 <= y < H:
            idx = (y * W + x) * 4
            pixels[idx] = r
            pixels[idx+1] = g
            pixels[idx+2] = b
            pixels[idx+3] = a

    def circle(cx, cy, radius, r, g, b, a=255, filled=True):
        for dy in range(-radius, radius+1):
            for dx in range(-radius, radius+1):
                if filled:
                    if dx*dx + dy*dy <= radius*radius:
                        put(cx+dx, cy+dy, r, g, b, a)
                else:
                    if abs(dx*dx + dy*dy - radius*radius) < radius * 2:
                        put(cx+dx, cy+dy, r, g, b, a)

    def rect(x1, y1, x2, y2, r, g, b, a=255):
        for y in range(y1, y2+1):
            for x in range(x1, x2+1):
                put(x, y, r, g, b, a)

    def line(x1, y1, x2, y2, r, g, b, a=255, thick=1):
        steps = max(abs(x2-x1), abs(y2-y1), 1)
        for i in range(steps+1):
            x = x1 + (x2-x1) * i // steps
            y = y1 + (y2-y1) * i // steps
            for t in range(-(thick//2), thick//2+1):
                put(x+t, y, r, g, b, a)
                put(x, y+t, r, g, b, a)

    # Background - dark red/brown circle
    circle(32, 32, 30, 30, 10, 10, 200)
    circle(32, 32, 28, 40, 15, 15, 255)

    # Crossed swords behind skull
    # Sword 1: top-left to bottom-right
    line(8, 12, 56, 52, 180, 180, 200, 255, 2)
    # Sword 2: top-right to bottom-left
    line(56, 12, 8, 52, 180, 180, 200, 255, 2)
    # Sword guards (crosspieces)
    rect(10, 14, 18, 16, 200, 170, 50)
    rect(46, 14, 54, 16, 200, 170, 50)
    # Sword pommels
    circle(7, 11, 2, 200, 170, 50)
    circle(57, 11, 2, 200, 170, 50)

    # Skull - main shape (cream/bone color)
    skull_color = (230, 220, 190)

    # Skull top (cranium)
    circle(32, 28, 14, *skull_color)
    # Skull bottom / jaw area
    rect(22, 32, 42, 40, *skull_color)
    # Jaw
    rect(24, 40, 40, 44, *skull_color)
    # Chin bump
    circle(32, 44, 5, *skull_color)

    # Eye sockets - black with red glow
    circle(26, 27, 4, 0, 0, 0)
    circle(38, 27, 4, 0, 0, 0)
    # Red eye glow (pupils)
    circle(26, 27, 2, 220, 40, 40)
    circle(38, 27, 2, 220, 40, 40)
    # Bright center
    put(26, 27, 255, 100, 100)
    put(38, 27, 255, 100, 100)

    # Nose hole
    put(31, 33, 60, 40, 30)
    put(32, 33, 60, 40, 30)
    put(33, 33, 60, 40, 30)
    put(31, 34, 60, 40, 30)
    put(32, 34, 60, 40, 30)
    put(33, 34, 60, 40, 30)

    # Goofy teeth (jagged)
    teeth_color = (255, 255, 240)
    for i, x in enumerate(range(24, 41, 2)):
        h = 3 if i % 2 == 0 else 5  # alternating tooth heights
        rect(x, 38, x+1, 38+h, *teeth_color)
        # tooth outline
        put(x, 38+h, 180, 170, 140)
        put(x+1, 38+h, 180, 170, 140)

    # Funny eyebrows (angry/goofy)
    line(21, 21, 28, 23, 80, 60, 40, 255, 2)  # left brow angled
    line(36, 23, 43, 21, 80, 60, 40, 255, 2)  # right brow angled

    # Kill counter badge (bottom right) - red circle with number
    circle(52, 52, 10, 200, 30, 30)
    circle(52, 52, 8, 220, 40, 40)
    # "K" letter in the badge
    for y in range(48, 57):
        put(49, y, 255, 255, 255)
    line(49, 52, 55, 48, 255, 255, 255, 255, 1)
    line(49, 52, 55, 56, 255, 255, 255, 255, 1)

    # Sparkle effects
    for sx, sy in [(12, 8), (52, 6), (8, 48)]:
        put(sx, sy, 255, 255, 100)
        put(sx-1, sy, 200, 200, 80)
        put(sx+1, sy, 200, 200, 80)
        put(sx, sy-1, 200, 200, 80)
        put(sx, sy+1, 200, 200, 80)

    return pixels


def create_ico(png_data, filepath):
    """Create a .ico file from PNG data."""
    # ICO with embedded PNG (simpler than BMP)
    icon_dir = struct.pack('<HHH', 0, 1, 1)  # reserved, type=icon, count=1
    # Entry: width, height, colors, reserved, planes, bpp, size, offset
    entry = struct.pack('<BBBBHHII', 64, 64, 0, 0, 1, 32, len(png_data), 22)

    with open(filepath, 'wb') as f:
        f.write(icon_dir + entry + png_data)


if __name__ == '__main__':
    pixels = draw_icon()
    png_data = create_png(64, 64, pixels)

    ico_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'killtracker.ico')
    create_ico(png_data, ico_path)
    print(f'Icon created: {ico_path}')

    # Also save as PNG for preview
    png_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'killtracker.png')
    with open(png_path, 'wb') as f:
        f.write(png_data)
    print(f'PNG preview: {png_path}')
