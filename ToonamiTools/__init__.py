"""Toonami processing components exposed without eager import side effects."""

from API.utils.LazyExports import make_lazy_getattr

_EXPORTS = {
    "ToonamiChecker": (".ToonamiChecker", "ToonamiChecker"),
    "MediaProcessor": (".LineupPrep", "MediaProcessor"),
    "ToonamiEncoder": (".BumpEncoder", "ToonamiEncoder"),
    "UncutEncoder": (".UncutEncoder", "UncutEncoder"),
    "FilterAndMove": (".EpisodeFilter", "FilterAndMove"),
    "AnimeFileOrganizer": (".CommercialInjectorPrep", "AnimeFileOrganizer"),
    "LineupLogic": (".CommercialInjector", "LineupLogic"),
    "Multilineup": (".MultiLineup", "Multilineup"),
    "BlockIDCreator": (".BlockMaker", "BlockIDCreator"),
    "FolderMaker": (".FolderMaker", "FolderMaker"),
    "ShowScheduler": (".Merger", "ShowScheduler"),
    "GetPlexTimestamps": (".GetTimestampPlex", "GetPlexTimestamps"),
    "FileProcessor": (".ExtraBumps", "FileProcessor"),
    "PlexAutoSplitter": (".PlexAutoSplitter", "PlexAutoSplitter"),
    "PlexLibraryUpdater": (".RenameSplitPlex", "PlexLibraryUpdater"),
    "PlexToDizqueTVSimplified": (".PlexToDizqueTV", "PlexToDizqueTVSimplified"),
    "PlexServerList": (".LoginToPlex", "PlexServerList"),
    "PlexLibraryManager": (".LoginToPlex", "PlexLibraryManager"),
    "PlexLibraryFetcher": (".LoginToPlex", "PlexLibraryFetcher"),
    "DizqueTVManager": (".FlexInjector", "DizqueTVManager"),
    "PlexToTunarr": (".PlexToTunarr", "PlexToTunarr"),
    "CutlessFinalizer": (".CutlessFinalization", "CutlessFinalizer"),
    "ComBreakToComBreakDirect": (".ComBreakToComBreakDirect", "ComBreakToComBreakDirect"),
    "InfiniteChannelExtender": (".InfiniteChannelExtender", "InfiniteChannelExtender"),
    "BumpCalculator": (".BumpCalculator", "BumpCalculator"),
    "PostCutBumpFilter": (".PostCutBumpFilter", "PostCutBumpFilter"),
}

__all__ = list(_EXPORTS)

__getattr__ = make_lazy_getattr(_EXPORTS, __name__, globals())
