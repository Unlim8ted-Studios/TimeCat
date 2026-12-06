"""Enable graph tracing only when its UI or an armed breakpoint needs it."""


def has_breakpoints(value):
    if isinstance(value,dict):
        if value.get('breakpoint') is True:return True
        return any(has_breakpoints(item) for key,item in value.items()
                   if key not in ('artwork','editor','blueprint','level'))
    if isinstance(value,list):return any(has_breakpoints(item) for item in value)
    return False
