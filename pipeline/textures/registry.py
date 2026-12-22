"""name -> function(tile, name) that synthesises and writes one texture set."""
SURFACES = {}
DETAILS = {}


def surface(name, scale=1):
    """scale: supersampling factor of the working grid over the shipped resolution."""
    def add(fn):
        SURFACES[name] = (fn, scale)
        return fn
    return add


def detail(name, tile_mm, res=1024, scale=1):
    def add(fn):
        DETAILS[name] = (fn, tile_mm, res, scale)
        return fn
    return add
