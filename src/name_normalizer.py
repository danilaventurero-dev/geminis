"""
Normalización de nombres de equipos y ligas para matching consistente.
"""

import unicodedata


def normalize_name(name: str) -> str:
    """
    Normalizar nombre removiendo acentos, convirtiendo a mayúsculas y limpiando espacios.
    
    Args:
        name: Nombre a normalizar
        
    Returns:
        Nombre normalizado (mayúsculas, sin acentos, espacios únicos)
        
    Examples:
        >>> normalize_name("Atlético Tucumán")
        'ATLETICO TUCUMAN'
        >>> normalize_name("São Paulo FC")
        'SAO PAULO FC'
        >>> normalize_name("  O'Higgins  ")
        "O'HIGGINS"
    """
    if not name:
        return ""
    
    # Remover acentos
    name_nfd = unicodedata.normalize('NFD', name)
    name_without_accents = ''.join(
        char for char in name_nfd 
        if unicodedata.category(char) != 'Mn'
    )
    
    # Convertir a mayúsculas
    name_upper = name_without_accents.upper()
    
    # Limpiar espacios múltiples
    name_clean = ' '.join(name_upper.split())
    
    return name_clean


def names_match(name1: str, name2: str) -> bool:
    """
    Verificar si dos nombres son equivalentes después de normalizar.
    
    Args:
        name1: Primer nombre
        name2: Segundo nombre
        
    Returns:
        True si los nombres normalizados son iguales
        
    Examples:
        >>> names_match("Atlético Madrid", "Atletico Madrid")
        True
        >>> names_match("São Paulo", "Sao Paulo")
        True
        >>> names_match("Real Madrid", "Barcelona")
        False
    """
    return normalize_name(name1) == normalize_name(name2)
