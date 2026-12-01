from PIL import Image, ImageDraw


def create_app_icon(filename="app_icon.ico"):
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Основа — скругленный квадрат с градиентом (синий -> фиолетовый)
    for y in range(size):
        ratio = y / size
        r = int(28 + ratio * 95)
        g = int(115 - ratio * 45)
        b = int(235 - ratio * 25)
        draw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle([12, 12, size - 12, size - 12], radius=54, fill=255)
    img.putalpha(mask)

    draw = ImageDraw.Draw(img)

    # Белое облачко сообщения в центре
    draw.rounded_rectangle([46, 54, 210, 168], radius=34, fill=(255, 255, 255, 250))
    draw.polygon([(74, 166), (112, 166), (66, 204)], fill=(255, 255, 255, 250))

    # Три цветных кружка-палитры внутри облачка
    dots = [
        (92, 111, (235, 64, 52, 255)),    # Красный
        (128, 111, (46, 204, 113, 255)),  # Зеленый
        (164, 111, (241, 196, 15, 255)),  # Желтый
    ]
    for cx, cy, col in dots:
        draw.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=col)

    img.save(
        filename,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Готово! Иконка сохранена как {filename}")


if __name__ == "__main__":
    create_app_icon()
