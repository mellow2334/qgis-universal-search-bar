# -*- coding: utf-8 -*-
def classFactory(iface):
    from .universal_search import UniversalSearchPlugin
    return UniversalSearchPlugin(iface)
