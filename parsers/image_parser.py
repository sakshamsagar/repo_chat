"""
Parses image files (screenshots, plots, diagrams) using a local BLIP
captioning model (free, runs on CPU). The caption becomes searchable text
so the chatbot can answer "what does the screenshot show".

The model is loaded lazily and only once (it's a few hundred MB download
on first run).
"""
from PIL import Image

_processor = None
_model = None


def _load_model():
    global _processor, _model
    if _model is None:
        from transformers import BlipProcessor, BlipForConditionalGeneration
        _processor = BlipProcessor.from_pretrained("Salesforce/blip-image-captioning-base")
        _model = BlipForConditionalGeneration.from_pretrained("Salesforce/blip-image-captioning-base")
    return _processor, _model


def parse_image_file(filepath: str, caption_images: bool = True) -> dict:
    result = {
        "filepath": filepath,
        "stats": {},
        "chunks": [],
        "caption": None,
    }

    try:
        img = Image.open(filepath).convert("RGB")
        result["stats"] = {"width": img.width, "height": img.height, "format": img.format}
    except Exception as e:
        result["parse_error"] = str(e)
        return result

    if caption_images:
        try:
            processor, model = _load_model()
            inputs = processor(img, return_tensors="pt")
            out = model.generate(**inputs, max_new_tokens=40)
            caption = processor.decode(out[0], skip_special_tokens=True)
            result["caption"] = caption
            result["chunks"].append({
                "text": f"Image {filepath} ({img.width}x{img.height}). Caption: {caption}",
                "metadata": {"filepath": filepath, "type": "image_caption"},
            })
        except Exception as e:
            result["caption_error"] = str(e)

    return result