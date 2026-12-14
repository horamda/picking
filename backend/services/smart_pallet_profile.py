"""Draft physical metadata; never certifies a load."""
KEY = "_smart_pallet_v1"
FIELDS = {"width_mm": (1,10000), "depth_mm": (1,10000),
          "height_mm": (1,10000), "weight_g": (1,10000000),
          "max_above_g": (0,100000000), "support_pct": (1,100),
          "max_layers": (1,100)}
FLAGS = ("rotate", "can_be_base", "can_support")

def normalize_profile(data):
    if not isinstance(data,dict) or set(data)-set(FIELDS)-set(FLAGS)-{"source","active"}:
        raise ValueError("Perfil inválido o campos desconocidos")
    result = {}
    for key,(lo,hi) in FIELDS.items():
        value = data.get(key)
        if value is not None and (type(value) is not int or not lo<=value<=hi):
            raise ValueError("Valor inválido: "+key)
        result[key]=value
    for key in FLAGS:
        value=data.get(key)
        if value is not None and type(value) is not bool:
            raise ValueError("Valor inválido: "+key)
        result[key]=value
    source=data.get("source","")
    if not isinstance(source,str) or len(source)>500:
        raise ValueError("Fuente inválida")
    result["source"]=source.strip()
    active=data.get("active",False)
    if type(active) is not bool:
        raise ValueError("Estado inválido")
    result["active"]=active
    return result
