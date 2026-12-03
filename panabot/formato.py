"""Utilidades de formato para mostrar cifras en pesos colombianos."""


def pesos(valor: float | int | None) -> str:
    if valor is None:
        return "(ilegible)"
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(round(valor)):,}".replace(",", ".")


def nombre_turno(turno: str | None) -> str:
    return {"manana": "mañana", "tarde": "tarde"}.get(turno or "", "(sin turno)")
