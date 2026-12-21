"""Reconstruct a native 4K canvas; reuse only unscaled original brand pixels."""
from pathlib import Path
from PIL import Image, ImageColor, ImageDraw, ImageFont
import shutil


def build_native(root, design_root, config, broadcast):
    root=Path(root)
    target=root/broadcast["template_aliases"][0]
    target.parent.mkdir(parents=True,exist_ok=True)
    source=next((root/p for p in config["template_source_aliases"] if (root/p).is_file()),None)
    if source is None:
        raise FileNotFoundError("Approved template artwork missing")
    width,height=broadcast["width"],broadcast["height"]
    if (width,height)!=(3840,2160):
        raise ValueError("Native UHD canvas required")
    with Image.open(source) as original:
        original=original.convert("RGB")
        if original.size==(width,height):
            image=original.copy()
        else:
            crops=config["brand_crops"]
            if list(original.size)!=crops["reference_size"]:
                raise ValueError("Unreviewed artwork dimensions; cannot identify brand regions")
            image=Image.new("RGB",(width,height),broadcast["background_color"])
            d=ImageDraw.Draw(image)
            # Direct 4K geometry, no scaling of the original background.
            d.polygon([(0,0),(900,0),(720,300),(0,300)],fill="#061025")
            d.polygon([(width-900,0),(width,0),(width,300),(width-720,300)],fill="#110c2b")
            d.line([(0,300),(720,300),(900,0)],fill="#18cfff",width=9)
            d.line([(width,300),(width-720,300),(width-900,0)],fill="#be46ff",width=9)
            left=original.crop(tuple(crops["left"]))
            right=original.crop(tuple(crops["right"]))
            image.paste(left,(20,0))
            image.paste(right,(width-right.width-30,24))
            d=ImageDraw.Draw(image)
            d.rounded_rectangle((60,1950,width-60,2100),radius=34,fill="#071020",outline="#16c9fc",width=6)
            font=ImageFont.truetype(str(Path(design_root)/"fonts"/broadcast["font_files"]["name"]),52)
            handles=config["footer_handles"]
            segment=(width-160)//len(handles)
            for i,handle in enumerate(handles):
                x=80+i*segment+segment//2
                if d.textlength(handle,font=font)>segment-25:
                    raise ValueError("Footer handle exceeds safe area")
                d.text((x,2025),handle,font=font,fill="#ffffff",anchor="mm")
                if i:
                    d.line((80+i*segment,1980,80+i*segment,2070),fill="#f3b63f",width=3)
    image.save(target,format="PNG")
    for alias in broadcast["template_aliases"][1:3]:
        p=root/alias
        p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(target,p)
    with Image.open(target) as check:
        if check.size!=(3840,2160):
            raise ValueError("Native template dimensions mismatch")
    return target
