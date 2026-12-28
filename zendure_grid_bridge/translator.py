"""Pure wire-format conversion. No cache, scheduler, broker, meter or setpoint calculation."""
import math

POWER = frozenset(("acMode","inputLimit","outputLimit","smartMode"))
# Explicitly supported direct property writes from the installed Hyper interface.
SETTINGS = {
    "minSoc": (0,1000), "socSet": (0,1000), "gridReverse": (0,1),
}
class TranslationError(ValueError):
    pass

def integer(value, key, low, high):
    if type(value) not in (int,float) or not math.isfinite(value) or int(value)!=value or not low<=value<=high:
        raise TranslationError(f"{key}: ganze Zahl zwischen {low} und {high} erforderlich")
    return int(value)

def hyper_command(properties, device_id):
    """One explicit complete power request -> one deviceAutomation message.
    Missing/contradictory inputs never use an old report as a substitute.
    Non-power settings are copied verbatim; no delayed fetchHems or other write.
    """
    if not isinstance(properties,dict) or not properties:
        raise TranslationError("properties fehlt")
    keys=set(properties)
    if not keys & POWER:
        if not keys<=SETTINGS.keys():
            raise TranslationError("Nicht verifizierte Hyper-Eigenschaft: "+", ".join(sorted(keys-SETTINGS.keys())))
        for key,value in properties.items():
            integer(value,key,*SETTINGS[key])
        return "properties/write", {"properties":dict(properties)}
    if not {"acMode","inputLimit","outputLimit"}<=keys or not keys<=POWER:
        raise TranslationError("Vollständiger Leistungsbefehl nötig: acMode, inputLimit, outputLimit; keine zusätzlichen Eigenschaften")
    ac=integer(properties["acMode"],"acMode",1,2)
    inp=integer(properties["inputLimit"],"inputLimit",0,1200)
    out=integer(properties["outputLimit"],"outputLimit",0,1200)
    smart=integer(properties["smartMode"],"smartMode",0,1) if "smartMode" in keys else None
    if (ac==1 and out!=0) or (ac==2 and inp!=0):
        raise TranslationError("Widersprüchliche Richtung und Leistungsgrenzen")
    # At zero input AND output, both valid smartMode values (or omission)
    # are an explicit stop request. Use the existing Hyper power_off encoding.
    if smart==0 and (inp or out):
        raise TranslationError("smartMode AUS widerspricht einer Leistung ungleich null")
    if inp:
        program,model=1,8
        value={"chargingType":1,"price":2,"chargingPower":inp,"prices":[1]*24,"outPower":0,"freq":0}
    elif out:
        program,model=2,8
        value={"chargingType":0,"chargingPower":0,"freq":0,"outPower":out}
    else:
        # Exact upstream Hyper2000.power_off() encoding, not an inferred target.
        program,model=0,0
        value={"chargingType":0,"chargingPower":0,"freq":0,"outPower":0}
    return "function/invoke", {"function":"deviceAutomation","deviceKey":device_id,
        "arguments":[{"autoModelProgram":program,"autoModelValue":value,"msgType":1,"autoModel":model}]}
