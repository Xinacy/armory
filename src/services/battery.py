import ctypes
import ctypes.util


CoreFoundation = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
IOKit = ctypes.CDLL(ctypes.util.find_library("IOKit"))

CFTypeRef = ctypes.c_void_p
CFArrayRef = ctypes.c_void_p
CFDictionaryRef = ctypes.c_void_p
CFStringRef = ctypes.c_void_p
CFIndex = ctypes.c_long
Boolean = ctypes.c_ubyte


CoreFoundation.CFRelease.argtypes = [CFTypeRef]
CoreFoundation.CFRelease.restype = None

CoreFoundation.CFArrayGetCount.argtypes = [CFArrayRef]
CoreFoundation.CFArrayGetCount.restype = CFIndex

CoreFoundation.CFArrayGetValueAtIndex.argtypes = [CFArrayRef, CFIndex]
CoreFoundation.CFArrayGetValueAtIndex.restype = CFTypeRef

CoreFoundation.CFDictionaryGetValue.argtypes = [CFDictionaryRef, CFTypeRef]
CoreFoundation.CFDictionaryGetValue.restype = CFTypeRef

CoreFoundation.CFStringCreateWithCString.argtypes = [
    CFTypeRef,
    ctypes.c_char_p,
    ctypes.c_uint32,
]
CoreFoundation.CFStringCreateWithCString.restype = CFStringRef

CoreFoundation.CFStringGetCString.argtypes = [
    CFStringRef,
    ctypes.c_char_p,
    CFIndex,
    ctypes.c_uint32,
]
CoreFoundation.CFStringGetCString.restype = Boolean

CoreFoundation.CFNumberGetValue.argtypes = [
    CFTypeRef,
    ctypes.c_int,
    ctypes.c_void_p,
]
CoreFoundation.CFNumberGetValue.restype = Boolean

CoreFoundation.CFBooleanGetValue.argtypes = [CFTypeRef]
CoreFoundation.CFBooleanGetValue.restype = Boolean


IOKit.IOPSCopyPowerSourcesInfo.argtypes = []
IOKit.IOPSCopyPowerSourcesInfo.restype = CFTypeRef

IOKit.IOPSCopyPowerSourcesList.argtypes = [CFTypeRef]
IOKit.IOPSCopyPowerSourcesList.restype = CFArrayRef

IOKit.IOPSGetPowerSourceDescription.argtypes = [CFTypeRef, CFTypeRef]
IOKit.IOPSGetPowerSourceDescription.restype = CFDictionaryRef

IOKit.IOPSGetProvidingPowerSourceType.argtypes = [CFTypeRef]
IOKit.IOPSGetProvidingPowerSourceType.restype = CFStringRef


kCFStringEncodingUTF8 = 0x08000100
kCFNumberIntType = 9
kCFNumberDoubleType = 13


def cfstr(py_string: str) -> CFStringRef:
    return CoreFoundation.CFStringCreateWithCString(
        None,
        py_string.encode("utf-8"),
        kCFStringEncodingUTF8,
    )


def cfstring_to_py(value: CFStringRef) -> str | None:
    if not value:
        return None

    buffer = ctypes.create_string_buffer(4096)
    ok = CoreFoundation.CFStringGetCString(
        value,
        buffer,
        len(buffer),
        kCFStringEncodingUTF8,
    )
    if not ok:
        return None

    return buffer.value.decode("utf-8", errors="replace")


def cfnumber_to_int(value: CFTypeRef) -> int | None:
    if not value:
        return None

    out = ctypes.c_int()
    ok = CoreFoundation.CFNumberGetValue(
        value,
        kCFNumberIntType,
        ctypes.byref(out),
    )
    return out.value if ok else None


def cfboolean_to_bool(value: CFTypeRef) -> bool | None:
    if not value:
        return None
    return bool(CoreFoundation.CFBooleanGetValue(value))


def dict_get_cf(dictionary: CFDictionaryRef, key: str) -> CFTypeRef:
    key_ref = cfstr(key)
    try:
        return CoreFoundation.CFDictionaryGetValue(dictionary, key_ref)
    finally:
        CoreFoundation.CFRelease(key_ref)


def dict_get_string(dictionary: CFDictionaryRef, key: str) -> str | None:
    return cfstring_to_py(dict_get_cf(dictionary, key))


def dict_get_int(dictionary: CFDictionaryRef, key: str) -> int | None:
    return cfnumber_to_int(dict_get_cf(dictionary, key))


def dict_get_bool(dictionary: CFDictionaryRef, key: str) -> bool | None:
    return cfboolean_to_bool(dict_get_cf(dictionary, key))


def read_battery():
    snapshot = IOKit.IOPSCopyPowerSourcesInfo()
    if not snapshot:
        raise RuntimeError("IOPSCopyPowerSourcesInfo returned NULL")

    try:
        sources = IOKit.IOPSCopyPowerSourcesList(snapshot)

        if not sources:
            return None

        try:
            count = CoreFoundation.CFArrayGetCount(sources)
            batteries = []

            for i in range(count):
                ps = CoreFoundation.CFArrayGetValueAtIndex(sources, i)
                desc = IOKit.IOPSGetPowerSourceDescription(snapshot, ps)

                if not desc:
                    continue

                name = dict_get_string(desc, "Name")
                transport_type = dict_get_string(desc, "Transport Type")
                ps_type = dict_get_string(desc, "Type")
                current_capacity = dict_get_int(desc, "Current Capacity")
                max_capacity = dict_get_int(desc, "Max Capacity")
                design_capacity = dict_get_int(desc, "DesignCapacity")
                is_charging = dict_get_bool(desc, "Is Charging")
                is_charged = dict_get_bool(desc, "Is Charged")
                external_connected = dict_get_bool(desc, "External Connected")
                time_to_empty = dict_get_int(desc, "Time to Empty")
                time_to_full = dict_get_int(desc, "Time to Full")
                cycle_count = dict_get_int(desc, "Cycle Count")

                percentage = None
                if current_capacity is not None and max_capacity:
                    percentage = round((current_capacity / max_capacity) * 100, 2)
                    # current_capacity = percentage since max = 100

                batteries.append(
                    {
                        "name": name,
                        "type": ps_type,
                        "transport_type": transport_type,
                        "current_capacity": current_capacity,
                        "max_capacity": max_capacity,
                        "design_capacity": design_capacity,
                        "percentage": percentage,
                        "is_charging": is_charging,
                        "is_charged": is_charged,
                        "external_connected": external_connected,
                        "time_to_empty_minutes": time_to_empty,
                        "time_to_full_minutes": time_to_full,
                        "cycle_count": cycle_count,
                    }
                )

            return batteries[0]

        finally:
            CoreFoundation.CFRelease(sources)

    finally:
        CoreFoundation.CFRelease(snapshot)
