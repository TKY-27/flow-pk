"""name -> function(tile, name) that synthesises and writes one texture set.

The renderer tiles rows without `pattern = true` stochastically, in patches. Nothing long or unique may go in those:
a crack would end at a patch border. Cracks, leaks and repairs are decals.
"""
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
