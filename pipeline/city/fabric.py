"""How the quarter grew: streets, water lines, squares, and the plots between them.

The order is historical. Streams ran from the escarpment to the harbour. Lanes followed them, and houses followed the lanes.
Wide streets came later and bent with the ground, except the avenue and the Avenida do Hospital, which were cut straight.
Institutions took whole plots. Everything else is divided into parcels whose party walls stand square to their own street.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

#: The slice and the ground modelled with it. Nothing here may move the plots or streets inside this window.
FROZEN = box(360.0, 170.0, 565.0, 365.0)

#: name -> (centreline, width between house fronts, carriageway width)
STREETS = {
    "Avenida da Linha": ([(0, 341), (1000, 341)], 30.0, 0.0),
    "Rua do Sal": ([(0, 233), (62, 226), (128, 209), (196, 197), (268, 193), (340, 191), (600, 191), (662, 186), (742, 171), (830, 163), (918, 164), (1000, 156)], 14.0, 7.6),
    "Rua do Telégrafo": ([(0, 459), (70, 455.5), (150, 454), (232, 447), (300, 445), (372, 452), (440, 456), (520, 453), (590, 449), (668, 451), (752, 454), (850, 456), (930, 449), (1000, 440)], 14.0, 8.4),
    "Rua do Mirante": ([(0, 556), (90, 566), (170, 572), (262, 569), (345, 561), (430, 565), (520, 571), (610, 568), (700, 561), (790, 566), (880, 570), (1000, 562)], 15.0, 9.0),
    "Rua do Cais": ([(0, 79), (90, 73), (210, 69), (330, 67), (470, 68), (600, 68), (720, 71), (830, 78), (1000, 88)], 20.0, 11.0),
    "Rua da Alfândega": ([(203, 58), (196, 110), (189, 165), (197, 215), (204, 262), (197, 326)], 13.0, 8.0),
    "Rua dos Cordoeiros": ([(383, 58), (379, 110), (379, 170), (379, 356), (376, 402), (381, 456)], 14.0, 8.0),
    "Rua do Estaleiro": ([(549, 58), (553, 110), (555, 170), (555, 365)], 14.0, 7.0),
    "Avenida do Hospital": ([(751, 326), (751, 700)], 18.0, 11.2),
    "Rua da Estação": ([(934, 58), (938, 160), (937, 341), (935, 450), (938, 570), (936, 700)], 14.0, 8.0),
    # The two old roads. They are older than every straight street and cut across all of them.
    "Calçada Velha": ([(-2, 112), (58, 150), (112, 192), (166, 236), (214, 282), (246, 326), (256, 358), (276, 372)], 9.5, 5.0),
    "Calçada do Mirante": ([(316, 410), (322, 446), (338, 492), (362, 540), (376, 574), (404, 622), (424, 664), (438, 700)], 8.5, 4.6),
    "Calçada da Barca": ([(700, 58), (724, 108), (752, 152), (792, 186), (832, 214), (851, 262), (886, 304), (912, 330), (918, 358), (936, 392)], 9.0, 5.0),
}

#: Old water lines and the lanes that branch from them: name -> (line, width). They ignore the wide streets.
LANES = {
    "Travessa do Canal": ([(66, 700), (72, 640), (58, 576), (61, 556)], 4.0),
    "Beco do Arquivo": ([(98, 462), (97, 446), (98, 398), (92, 356)], 4.0),
    "Travessa da Fonte Seca": ([(141, 700), (146, 652), (134, 600), (139, 562), (141, 520), (133, 482), (143, 448), (142, 424), (151, 398), (150, 352)], 3.8),
    "Travessa da Fonte Seca, baixo": ([(146, 330), (137, 296), (140, 262), (128, 232), (117, 208), (124, 172), (134, 142), (131, 104), (138, 78)], 3.4),
    "Beco das Redes": ([(70, 330), (80, 300), (74, 270), (62, 246), (66, 214), (74, 180), (71, 134), (76, 78)], 3.2),
    "Rua da Bica": ([(262, 700), (268, 660), (280, 622), (283, 584), (289, 548), (296, 508), (290, 470), (278, 440)], 4.2),
    "Rua da Bica, baixo": ([(250, 330), (246, 304), (252, 272), (243, 240), (250, 208), (262, 178), (255, 144), (259, 108), (268, 76)], 3.6),
    "Beco do Loureiro": ([(329, 700), (326, 650), (333, 612), (329, 574), (333, 540), (330, 505), (336, 466)], 3.4),
    "Travessa dos Telhadores": ([(296, 330), (292, 300), (297, 274), (290, 246), (294, 214), (303, 186), (311, 150), (314, 112), (322, 76)], 3.2),
    "Travessa das Cordas, baixo": ([(442, 170), (446, 150), (438, 128), (444, 104), (438, 76)], 4.0),
    "Beco do Sal": ([(510, 170), (506, 148), (512, 122), (508, 96), (514, 74)], 4.0),
    "Travessa do Carvão": ([(448, 365), (452, 384), (444, 404), (438, 428), (443, 452), (452, 480), (450, 508), (456, 540), (449, 572), (441, 610), (446, 652), (438, 700)], 3.6),
    "Beco da Lenha": ([(494, 365), (497, 386), (510, 402), (516, 426), (511, 452), (502, 482), (506, 520), (499, 560), (496, 600), (503, 640), (498, 700)], 3.4),
    "Travessa das Amoras": ([(662, 352), (660, 392), (663, 432), (656, 456), (645, 486), (642, 520), (651, 556), (644, 598), (652, 644), (646, 700)], 3.8),
    "Rua da Prensa": ([(706, 352), (709, 384), (703, 416), (707, 450), (696, 482), (691, 520), (700, 556), (706, 602), (698, 650), (704, 700)], 3.6),
    "Travessa da Cisterna": ([(606, 330), (608, 306), (602, 280), (610, 248), (605, 214), (616, 182), (628, 154), (622, 126), (630, 72)], 3.6),
    "Beco dos Baldes": ([(655, 330), (651, 300), (658, 270), (652, 236), (660, 204), (681, 172), (690, 144), (687, 112), (694, 74)], 3.4),
    "Travessa do Hospital": ([(808, 352), (809, 396), (806, 440), (799, 470), (797, 520), (801, 556), (848, 588), (846, 640), (853, 700)], 4.0),
    "Rua dos Padeiros": ([(816, 330), (812, 300), (818, 270), (826, 240), (832, 206), (820, 170), (814, 134), (820, 80)], 3.8),
    "Beco do Poço": ([(871, 330), (868, 304), (874, 276), (868, 250), (878, 214), (888, 178), (880, 146), (886, 112), (880, 84)], 3.4),
    "Travessa da Estação": ([(864, 352), (867, 384), (862, 416), (866, 452)], 3.8),
    # Cross lanes: the backs of the first plots, never quite parallel to anything.
    "Beco do Moinho": ([(8, 402), (34, 398), (72, 397), (112, 399), (152, 401), (190, 396)], 4.0),
    "Beco da Cal": ([(8, 268), (44, 266), (88, 266), (132, 262), (166, 264), (203, 258)], 3.6),
    "Escadinhas do Muro": ([(8, 150), (40, 134), (74, 135), (112, 131), (150, 138), (190, 128)], 3.6),
    "Beco das Freiras": ([(8, 512), (46, 508), (92, 509), (136, 513), (190, 506)], 3.6),
    "Beco do Tanque": ([(206, 266), (236, 262), (262, 268), (294, 262), (330, 268), (356, 260), (360, 260), (372, 260)], 4.0),
    "Travessa da Prata": ([(192, 134), (222, 132), (258, 138), (300, 131), (340, 135), (379, 132)], 3.4),
    "Travessa do Oleiro": ([(194, 512), (240, 520), (290, 510), (332, 513), (345, 511)], 3.4),
    "Beco do Farol": ([(379, 134), (412, 137), (442, 132), (470, 136), (510, 133), (553, 130)], 3.6),
    "Beco do Sino": ([(380, 404), (410, 402), (446, 404), (478, 398), (512, 399), (556, 396)], 3.8),
    "Travessa do Prelo": ([(388, 516), (420, 512), (453, 508), (478, 511), (504, 516), (548, 508)], 3.6),
    "Beco do Limoeiro": ([(562, 274), (565, 274), (590, 273), (606, 274), (632, 270), (656, 272), (751, 270)], 4.0),
    "Travessa dos Marinheiros": ([(553, 134), (590, 132), (626, 136), (660, 130), (690, 135), (751, 133)], 3.6),
    "Beco da Luz": ([(556, 374), (600, 374), (642, 374), (662, 398), (706, 400), (751, 398)], 3.8),
    "Travessa do Coro": ([(548, 512), (600, 516), (644, 510), (692, 510), (751, 514)], 3.4),
    "Beco do Mercado": ([(751, 264), (786, 264), (814, 262), (850, 264), (870, 262), (937, 265)], 3.8),
    "Travessa do Chumbo": ([(751, 134), (784, 136), (816, 134), (852, 137), (884, 133), (937, 136)], 3.6),
    "Beco dos Enfermeiros": ([(806, 400), (838, 401), (866, 398), (900, 400), (937, 399)], 4.0),
    "Escadinhas do Mirante": ([(8, 641), (44, 644), (72, 640), (110, 643), (146, 652)], 3.8),
    "Escadinhas do Sol": ([(196, 646), (236, 640), (268, 646), (300, 642), (328, 646), (383, 641)], 3.8),
    "Escadinhas do Farol": ([(383, 640), (412, 644), (445, 640), (474, 643), (503, 640), (557, 645)], 3.8),
    "Escadinhas da Encosta": ([(557, 642), (600, 645), (650, 640), (702, 645), (751, 641)], 3.8),
    # Streets of the south that shrink to lanes once they have crossed the avenue.
    "Travessa do Relógio": ([(197, 350), (203, 392), (198, 420), (203, 450), (194, 498), (197, 548), (206, 600), (199, 652), (204, 700)], 5.2),
    "Travessa dos Cordoeiros": ([(382, 454), (384, 490), (381, 530), (390, 566)], 5.0),
    "Travessa do Estaleiro": ([(556, 362), (558, 400), (551, 448), (545, 492), (552, 530), (561, 572), (553, 628), (560, 700)], 5.4),
    "Travessa do Miramar": ([(752, 60), (748, 112), (753, 168), (747, 214), (752, 272), (748, 330)], 5.0),
    "Travessa da Muralha": ([(751, 644), (800, 641), (850, 644), (937, 642)], 3.8),
}

#: Lane mouths that already open into the frozen window, exactly as they are drawn there.
MOUTHS = [box(440, 160, 444, 184.2), box(508, 160, 512, 184.2), box(446, 355.8, 450, 372), box(492, 355.8, 496, 372), box(335, 258, 372.2, 262), box(561.8, 272, 570, 276)]

#: Open ground that was never built on, or was cleared.
SQUARES = {
    "Praça do Relógio": Polygon([(262, 366), (374, 366), (372, 414), (312, 414), (310, 418), (264, 416)]),
    "Largo da Luz": Polygon([(562, 374), (572, 374), (570, 446), (560, 446)]),
    "Largo da Cisterna": Polygon([(596, 196), (616, 197), (622, 214), (606, 222), (594, 212)]),
    "Largo do Loureiro": Polygon([(326, 500), (346, 498), (354, 520), (330, 524)]),
    "Adro de São Telmo": Polygon([(640, 498), (662, 500), (664, 512), (642, 513)]),
    "Pátio das Ambulâncias": Polygon([(796, 458), (922, 458), (922, 479), (796, 479)]),
    "Pátio de serviço do hospital": Polygon([(916, 478), (931, 478), (931, 560), (916, 560)]),
    "Largo dos Padeiros": Polygon([(808, 200), (838, 196), (842, 212), (822, 222), (812, 214)]),
}

#: Institutions that hold their whole plot. Every other row of district.tbl is a zone of houses.
ANCHORS = {
    "Q01.1", "Q01.2", "Q01.3", "Q02.1", "Q02.2", "Q02.3", "Q02.4", "Q02.5", "Q03.1", "Q03.2", "Q03.4", "Q03.7", "Q04.1", "Q04.2", "Q04.4", "Q05.1", "Q05.2", "Q05.3", "Q06.1", "Q11.1", "Q11.2", "Q11.6", "Q13.1", "Q13.3",
    "Q18.1", "Q18.2", "Q18.3", "Q19.3", "Q19.5", "Q20.1", "Q21.1", "Q21.4", "Q22.1", "Q22.4", "Q23.1", "Q23.2", "Q23.3", "Q24.1", "Q24.3", "Q25.1", "Q25.2", "Q26.1", "Q26.2", "Q31.4", "Q32.1", "Q33.2", "Q34.1", "Q35.1", "Q35.2", "Q36.1",
    "Q41.1", "Q41.2", "Q41.5", "Q42.1", "Q42.4", "Q43.2", "Q43.3", "Q44.2", "Q44.4", "Q45.1", "Q46.1", "Q51.1", "Q51.2", "Q51.3", "Q51.4", "Q51.5",
}
#: Rows whose plots touch the frozen window. They keep the outline that the slice was built against.
KEEP = {"Q03.1", "Q03.3", "Q03.6", "Q13.2", "Q13.4", "Q17.1", "Q17.2", "Q42.5", "Q44.1", "Q43.1", "Q43.3", "Q43.5"}

BUILDABLE = Polygon([(14, 86), (120, 83), (240, 80), (400, 78.5), (560, 78.5), (700, 81), (830, 88.5), (992, 98), (992, 692), (14, 692)])


def _ribbon(line, width):
    return LineString(line).buffer(width / 2, cap_style="flat", join_style="mitre", mitre_limit=2.0)


@lru_cache(maxsize=1)
def corridors() -> Polygon:
    """Everything between house fronts: streets, lanes, squares. Inside the frozen window only the existing gaps count."""
    wide = unary_union([_ribbon(p, w) for p, w, _ in STREETS.values()])
    narrow = unary_union([_ribbon(p, w) for p, w in LANES.values()] + [g for g in SQUARES.values()]).difference(FROZEN)
    return unary_union([wide, narrow, *MOUTHS]).buffer(0)


def carriageways() -> list[tuple[str, Polygon]]:
    """Asphalt of the bent streets. Avenue and window are laid by streets.ROADS."""
    return [(n, _ribbon(p, c)) for n, (p, _, c) in STREETS.items() if c]


# --- parcels -------------------------------------------------------------------------------------------------------------------
def _biggest(g):
    return max((p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"), key=lambda p: p.area, default=Polygon())


def _halves(poly: Polygon, rng, wobble):
    """Cut across the long axis of the tightest box around a plot, not quite in the middle and not quite square."""
    r = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    e = np.array([r[1] - r[0], r[2] - r[1]])
    ln = np.linalg.norm(e, axis=1)
    k = int(np.argmax(ln))
    along, across = e[k] / ln[k], e[1 - k] / ln[1 - k]
    o = r[0] if k == 0 else r[1]
    at = o + along * ln[k] * rng.uniform(0.38, 0.62) + across * ln[1 - k] / 2
    a = np.radians(rng.normal() * wobble)
    d = np.array([across[0] * np.cos(a) - across[1] * np.sin(a), across[0] * np.sin(a) + across[1] * np.cos(a)])
    cut = LineString([at - d * 400, at + d * 400])
    return [p for p in shapely.ops.split(poly, cut).geoms if p.area > 1], ln[k], ln[1 - k]


def parcels(block: Polygon, rng, size=(400, 1000), wobble=3.5) -> list[Polygon]:
    """Divide a block the way heirs do: again and again across the longer side, until a plot is worth one house."""
    out, todo = [], [block]
    while todo:
        p = todo.pop()
        if p.area < rng.uniform(*size):
            out.append(p)
            continue
        parts, long_, short = _halves(p, rng, wobble)
        if len(parts) < 2 or long_ < 11 or min(q.area for q in parts) < 60 or short < 5:
            out.append(p)
        else:
            todo += parts
    return out


def frontage(plot: Polygon, open_ground) -> float:
    """Metres of a plot's outline that face a street, lane or square."""
    return plot.exterior.intersection(open_ground.buffer(0.15)).length


def front_edge(plot: Polygon, open_ground):
    """Longest edge toward open ground as (point, unit direction, inward normal)."""
    c = np.asarray(shapely.geometry.polygon.orient(plot, 1.0).exterior.coords)
    best, key = None, -1.0
    probe = open_ground.buffer(0.2)
    for p, q in zip(c[:-1], c[1:]):
        L = float(np.linalg.norm(q - p))
        if L < 0.5:
            continue
        d = (q - p) / L
        m = (p + q) / 2 + np.array([d[1], -d[0]]) * 0.1
        k = L if probe.contains(Point(m)) else L * 0.01
        if k > key:
            best, key = (p, d, np.array([-d[1], d[0]])), k
    return best


def beyond(plot: Polygon, front, depth: float, wobble=0.0) -> Polygon:
    """The part of a plot that lies deeper than `depth` behind its front."""
    p, d, n = front
    o = p + n * depth
    strip = Polygon([o - d * 300, o + d * 300, o + d * 300 + n * 300, o - d * 300 + n * 300])
    return _biggest(plot.intersection(affinity.rotate(strip, wobble, origin=tuple(o))))


def street_name(p: Point) -> tuple[str, float]:
    """Nearest named street or lane and the distance along it."""
    best = min(((LineString(line).distance(p) - w / 2, n, LineString(line).project(p)) for n, (line, w, *_) in (*STREETS.items(), *((k, (*v, 0)) for k, v in LANES.items()))), key=lambda t: t[0])
    return best[1].split(",")[0], best[2]
