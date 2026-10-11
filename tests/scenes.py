import numpy as np


TEMPLATE = np.random.default_rng(42).integers(35, 210, (19, 15, 3), dtype=np.uint8)


def scene(own=True, foreign=True, light=0, splash=False, second=False):
    image = np.random.default_rng(7).integers(35, 65, (180, 300, 3), dtype=np.uint8)
    if foreign:
        image[50:69, 35:50] = TEMPLATE
    if own:
        image[85:104, 150:165] = TEMPLATE
    if second:
        image[100:119, 230:245] = TEMPLATE
    if splash:
        image[75:115, 137:177] = 235
    return np.clip(image.astype(np.int16) + light, 0, 255).astype(np.uint8)
