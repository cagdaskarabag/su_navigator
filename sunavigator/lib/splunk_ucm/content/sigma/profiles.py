"""Log-source profiles: where the data of a Sigma rule lives in Splunk (sourcetype, event filter, field names).

A Sigma rule names its log source (``product``, ``category``, ``service``); Splunk needs a sourcetype and the field
names of the add-on that parses it. A profile is that mapping as data. The first profile that applies to a rule is
the primary search; every further profile whose fields can all be provided becomes a search variant.

These are defaults for the stock add-ons (Splunk Add-on for Sysmon, Splunk Add-on for Microsoft Windows with XML
rendering, Splunk Add-on for Amazon Web Services, Splunk Add-on for Okta Identity Cloud). They are not a statement
about any one environment: the operator's source mappings and the field profile show the difference, and a rule
whose log source has no profile is imported without a search and says so.
"""

import dataclasses
from typing import Any, Dict, FrozenSet, List, Optional, Tuple


@dataclasses.dataclass(frozen=True)
class Profile:
    key: str
    model: str
    sourcetypes: Tuple[str, ...]
    event_filter: str = ""
    fieldmap: Tuple[Tuple[str, str], ...] = ()
    only_fields: Optional[FrozenSet[str]] = None
    source: str = ""

    @property
    def prefix(self) -> str:
        names = ", ".join('"%s"' % s for s in self.sourcetypes)
        stype = 'sourcetype="%s"' % self.sourcetypes[0] if len(self.sourcetypes) == 1 else "sourcetype IN (%s)" % names
        if self.source:
            stype += ' source="%s"' % self.source
        return (stype + " " + self.event_filter).strip()

    def mapping(self) -> Dict[str, str]:
        return dict(self.fieldmap)

    def supports(self, fields: List[str]) -> bool:
        return self.only_fields is None or all(f in self.only_fields for f in fields)


# The stock Windows and Sysmon add-ons index every channel as sourcetype XmlWinEventLog with the channel in
# source, and rename the older per-channel sourcetypes (XmlWinEventLog:<channel>) to XmlWinEventLog at search
# time, so a search on the per-channel sourcetype never matches where the add-ons are installed (D-089).
WIN_ST = "XmlWinEventLog"
SYSMON_ST = "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational"
WINSEC_ST = "XmlWinEventLog:Security"
_EVENT_ID = (("EventID", "EventCode"),)


def _windows(key: str, model: str, channel_source: str, event_filter: str = "",
             fieldmap: Tuple[Tuple[str, str], ...] = (), only_fields: Optional[FrozenSet[str]] = None) -> Profile:
    return Profile(key, model, (WIN_ST,), event_filter, fieldmap, only_fields, channel_source)


def _sysmon(key: str, codes: str, extra: str = "") -> Profile:
    flt = ("EventCode IN (%s)" % codes) if "," in codes else "EventCode=%s" % codes
    return _windows("sysmon:" + key, "Sysmon", SYSMON_ST, (flt + " " + extra).strip())


# Sysmon event ids for Sigma's Windows categories.
_SYSMON_CATEGORIES = {
    "process_creation": "1", "image_load": "7", "network_connection": "3", "process_access": "10",
    "pipe_created": "17,18", "create_remote_thread": "8", "file_event": "11", "file_delete": "23,26",
    "registry_set": "13", "registry_event": "12,13,14", "dns_query": "22", "driver_load": "6",
    "create_stream_hash": "15", "registry_add": "12", "registry_delete": "12",
}
_REGISTRY_TYPES = {"registry_add": 'EventType="CreateKey"', "registry_delete": 'EventType IN ("DeleteKey", "DeleteValue")'}

_WINDOWS_SERVICES = {
    "security": ("Windows Security", WINSEC_ST), "system": ("Windows System", "XmlWinEventLog:System"),
    "application": ("Windows Application", "XmlWinEventLog:Application"),
    "sysmon": ("Sysmon", SYSMON_ST),
    "windefend": ("Windows Defender", "XmlWinEventLog:Microsoft-Windows-Windows Defender/Operational"),
    "powershell": ("PowerShell", "XmlWinEventLog:Microsoft-Windows-PowerShell/Operational"),
    "taskscheduler": ("Task Scheduler", "XmlWinEventLog:Microsoft-Windows-TaskScheduler/Operational"),
}

_SECURITY_4688 = _windows("windows-security:4688", "Windows Security 4688", WINSEC_ST, "EventCode=4688",
                          (("Image", "NewProcessName"), ("ParentImage", "ParentProcessName")),
                          frozenset({"Image", "ParentImage", "CommandLine"}))


def profiles_for(logsource: Any) -> List[Profile]:
    """Profiles that can serve a rule's ``logsource``; the first is the primary search. Empty when none applies."""
    if not isinstance(logsource, dict):
        return []
    product, category, service = (str(logsource.get(k) or "").lower() for k in ("product", "category", "service"))
    if product == "windows":
        if category in _SYSMON_CATEGORIES and not service:
            flt = _REGISTRY_TYPES.get(category, "")
            out = [_sysmon(category, _SYSMON_CATEGORIES[category], flt)]
            if category == "process_creation":
                out.append(_SECURITY_4688)
            return out
        if category in ("ps_script", "ps_module") and not service:
            code = "4104" if category == "ps_script" else "4103"
            return [_windows("windows-powershell:" + code, "PowerShell", _WINDOWS_SERVICES["powershell"][1],
                             "EventCode=" + code)]
        if service in _WINDOWS_SERVICES and not category:
            model, channel_source = _WINDOWS_SERVICES[service]
            return [_windows("windows-%s" % service, model, channel_source, "", _EVENT_ID)]
        return []
    if product == "aws" and service == "cloudtrail" and not category:
        return [Profile("aws-cloudtrail", "AWS CloudTrail", ("aws:cloudtrail",))]
    if product == "okta" and service == "okta" and not category:
        return [Profile("okta", "Okta", ("OktaIM2:log",))]
    return []


def profile_keys() -> List[str]:
    """Every profile key, for documentation and tests."""
    seen: List[str] = []
    for cat in _SYSMON_CATEGORIES:
        seen.append(profiles_for({"product": "windows", "category": cat})[0].key)
    seen.append(_SECURITY_4688.key)
    seen += ["windows-powershell:4104", "windows-powershell:4103"]
    seen += ["windows-%s" % s for s in _WINDOWS_SERVICES]
    seen += ["aws-cloudtrail", "okta"]
    return seen
