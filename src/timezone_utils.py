"""
Utilidades para manejo de zonas horarias.

Chile usa:
- UTC-3 (horario de verano, octubre-marzo)
- UTC-4 (horario estándar, abril-septiembre)
"""

from datetime import datetime, date, time, timedelta
from typing import Tuple
import pytz


# Zona horaria de Chile
CHILE_TZ = pytz.timezone('America/Santiago')


def get_chile_now() -> datetime:
    """
    Obtener fecha y hora actual en Chile.
    
    Returns:
        datetime con zona horaria de Chile
    """
    return datetime.now(CHILE_TZ)


def get_chile_today() -> date:
    """
    Obtener fecha actual en Chile.
    
    Returns:
        date de hoy en Chile
    """
    return get_chile_now().date()


def utc_to_chile(utc_dt: datetime) -> datetime:
    """
    Convertir datetime UTC a zona horaria de Chile.
    
    Args:
        utc_dt: datetime en UTC (sin zona horaria o con UTC)
    
    Returns:
        datetime en zona horaria de Chile
    """
    # Si no tiene zona horaria, asumimos que es UTC
    if utc_dt.tzinfo is None:
        utc_dt = pytz.utc.localize(utc_dt)
    
    # Convertir a Chile
    return utc_dt.astimezone(CHILE_TZ)


def chile_to_utc(chile_dt: datetime) -> datetime:
    """
    Convertir datetime de Chile a UTC.
    
    Args:
        chile_dt: datetime en zona horaria de Chile
    
    Returns:
        datetime en UTC (sin zona horaria)
    """
    # Si no tiene zona horaria, asumimos que es Chile
    if chile_dt.tzinfo is None:
        chile_dt = CHILE_TZ.localize(chile_dt)
    
    # Convertir a UTC y remover zona horaria
    return chile_dt.astimezone(pytz.utc).replace(tzinfo=None)


def get_chile_day_range_utc(chile_date: date) -> Tuple[datetime, datetime]:
    """
    Obtener el rango UTC que corresponde a un día completo en Chile.
    
    Por ejemplo, si chile_date es 2026-03-10:
    - Inicio: 2026-03-10 00:00:00 Chile → UTC
    - Fin: 2026-03-10 23:59:59 Chile → UTC
    
    Args:
        chile_date: Fecha en Chile
    
    Returns:
        Tupla (inicio_utc, fin_utc) sin zona horaria
    """
    # Inicio del día en Chile (00:00:00)
    chile_start = CHILE_TZ.localize(datetime.combine(chile_date, time.min))
    
    # Fin del día en Chile (23:59:59)
    chile_end = CHILE_TZ.localize(datetime.combine(chile_date, time.max))
    
    # Convertir a UTC
    utc_start = chile_start.astimezone(pytz.utc).replace(tzinfo=None)
    utc_end = chile_end.astimezone(pytz.utc).replace(tzinfo=None)
    
    return utc_start, utc_end


def format_chile_time(utc_dt: datetime) -> str:
    """
    Formatear datetime UTC como hora de Chile.
    
    Args:
        utc_dt: datetime en UTC
    
    Returns:
        String formateado "HH:MM" en hora de Chile
    """
    chile_dt = utc_to_chile(utc_dt)
    return chile_dt.strftime('%H:%M')


def format_chile_datetime(utc_dt: datetime) -> str:
    """
    Formatear datetime UTC como fecha y hora de Chile.
    
    Args:
        utc_dt: datetime en UTC
    
    Returns:
        String formateado "YYYY-MM-DD HH:MM" en hora de Chile
    """
    chile_dt = utc_to_chile(utc_dt)
    return chile_dt.strftime('%Y-%m-%d %H:%M')


def get_current_chile_offset() -> str:
    """
    Obtener el offset actual de Chile respecto a UTC.
    
    Returns:
        String como "UTC-3" o "UTC-4"
    """
    now_chile = get_chile_now()
    offset = now_chile.strftime('%z')
    
    # Convertir +/-HHMM a UTC+/-H
    hours = int(offset[:3])
    if hours >= 0:
        return f"UTC+{hours}"
    else:
        return f"UTC{hours}"


# Ejemplo de uso
if __name__ == "__main__":
    print("=== Utilidades de Zona Horaria de Chile ===\n")
    
    # Fecha y hora actual
    now_utc = datetime.utcnow()
    now_chile = get_chile_now()
    today_chile = get_chile_today()
    
    print(f"Ahora UTC: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Ahora Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Hoy en Chile: {today_chile}")
    print(f"Offset actual: {get_current_chile_offset()}\n")
    
    # Rango del día en Chile
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    print(f"Día completo en Chile ({today_chile}):")
    print(f"  Inicio UTC: {start_utc}")
    print(f"  Fin UTC: {end_utc}\n")
    
    # Conversión de ejemplo
    example_utc = datetime(2026, 3, 10, 22, 0, 0)  # 22:00 UTC
    example_chile = utc_to_chile(example_utc)
    print(f"Ejemplo de conversión:")
    print(f"  {example_utc} UTC")
    print(f"  = {example_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
