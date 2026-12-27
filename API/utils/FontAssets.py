"""Project-owned font assets shared by both HTTP interfaces.

The applications serve checked-in fonts; rebuilding their original CC0
sources is a development operation and never happens during a request.
"""

from pathlib import Path

FONT_DIRECTORY = Path(__file__).resolve().parents[2] / 'GUI' / 'absolution' / 'fonts'


def text_font_faces():
    """Return independent face declarations for the common UI family."""
    return [
        {'family': 'Breaker Text', 'file': f'BreakerText-{style}.ttf', 'weight': str(weight)}
        for style, weight in (('Regular', 400), ('Medium', 500), ('SemiBold', 600), ('Bold', 700))
    ]


def font_face_rules(faces):
    """Compile trusted, source-defined face declarations to local font URLs."""
    return '\n'.join(
        "@font-face {\n"
        f"  font-family: '{face['family']}';\n"
        f"  src: url('/fonts/{face['file']}') format('truetype');\n"
        f"  font-weight: {face.get('weight', 'normal')};\n"
        f"  font-style: {face.get('style', 'normal')};\n"
        "  font-display: swap;\n"
        "}"
        for face in faces
    )
