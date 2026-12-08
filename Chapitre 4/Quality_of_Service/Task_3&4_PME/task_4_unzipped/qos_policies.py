"""
qos_policies.py
===============
Defines the traffic classes and the four logical QoS profiles.

IMPORTANT - LOGICAL PROFILES AND GENERATED COMMANDS
---------------------------------------------------
The profiles below describe the intended treatment (for example "protect
critical traffic"). The numeric QoS parameters (bandwidth %, DSCP, policing
rate, queue limit) are still None here: those values live in the Packet
Tracer configuration, not in this file.

Each profile carries a `cisco_commands` list with the interface
`service-policy` switch commands for manual application. The block first
removes every known QoS policy from both interfaces and then attaches the
selected one, so it is safe to apply while another profile is active.
Nothing is executed from Python; verify the commands on the 3560-24PS
before use.

NOTE: VLANs and traffic classes are different concepts. A VLAN is a network
segment (e.g. VLAN 20 = Visitors); a traffic class describes the *kind* of
traffic (e.g. VoIP). Do not assume "everything in VLAN X is class Y".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


# --------------------------------------------------------------------------
# Traffic classes
# --------------------------------------------------------------------------
class TrafficClass(Enum):
    """The three kinds of traffic we distinguish."""

    # VoIP / IP telephony, essential business-server communications,
    # critical medical/technical applications (PACS/DICOM only if they are
    # really present in the simulation). Treatment: highest priority.
    CRITICAL = "CRITICAL"

    # Ordinary administration, laboratory, hospitalization, operating-room
    # and stock-management communications. Treatment: standard priority.
    NORMAL = "NORMAL"

    # Visitor Wi-Fi, background downloads, non-urgent updates, bulk transfers
    # and non-urgent backups. Treatment: lower priority / controlled rate.
    NON_ESSENTIAL = "NON_ESSENTIAL"


# --------------------------------------------------------------------------
# Treatment levels (short labels used in the profiles below)
# --------------------------------------------------------------------------
LEVEL_HIGH = "high_priority"
LEVEL_PROTECTED = "protected_high_priority"
LEVEL_MAXIMUM = "maximum_protection"
LEVEL_STANDARD = "standard"
LEVEL_CONTROLLED = "controlled"
LEVEL_REDUCED = "reduced_priority"
LEVEL_RESTRICTED = "strongly_restricted"


# --------------------------------------------------------------------------
# Data structures
# --------------------------------------------------------------------------
@dataclass
class ClassTreatment:
    """What a profile does for ONE traffic class (logical action only)."""

    level: str          # one of the LEVEL_* labels above
    description: str    # human-readable explanation of the logical action

    # Numeric parameters. None means "unset / not verified yet".
    bandwidth_percent: Optional[int] = None
    dscp: Optional[int] = None
    police_rate_kbps: Optional[int] = None
    queue_limit_packets: Optional[int] = None


@dataclass
class QoSProfile:
    """A complete logical QoS profile: one treatment per traffic class."""

    name: str
    description: str
    treatments: Dict[TrafficClass, ClassTreatment]

    # Cisco IOS switch commands, generated below for manual application.
    cisco_commands: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Profile names (use these constants instead of typing strings)
# --------------------------------------------------------------------------
STANDARD = "STANDARD"
PROTECT_CRITICAL = "PROTECT_CRITICAL"
EMERGENCY = "EMERGENCY"
SAFE_DEFAULT = "SAFE_DEFAULT"

# Every known profile, used to detach any previously attached policy.
PROFILE_NAMES = (STANDARD, PROTECT_CRITICAL, EMERGENCY, SAFE_DEFAULT)


def _switch_commands(profile_name: str) -> List[str]:
    """Commands that replace any known policy with `profile_name`."""
    # shortcut: only PROFILE_NAMES are detached; extend it if another policy
    # name is ever attached to these interfaces in Packet Tracer.
    commands = ["configure terminal"]
    for interface in ("fastEthernet 0/1", "fastEthernet 0/2"):
        commands.append(f"interface {interface}")
        for known in PROFILE_NAMES:
            commands.append(f"no service-policy output {known}")
        commands.append(f"service-policy output {profile_name}")
    commands.append("end")
    return commands


# --------------------------------------------------------------------------
# The four profiles. Edit the descriptions / numeric values here.
# --------------------------------------------------------------------------
PROFILES: Dict[str, QoSProfile] = {
    STANDARD: QoSProfile(
        name=STANDARD,
        description="Network is healthy. Everything is treated normally.",
        treatments={
            TrafficClass.CRITICAL: ClassTreatment(
                LEVEL_HIGH, "Normal high priority."),
            TrafficClass.NORMAL: ClassTreatment(
                LEVEL_STANDARD, "Standard treatment."),
            TrafficClass.NON_ESSENTIAL: ClassTreatment(
                LEVEL_STANDARD, "Standard treatment."),
        },
        cisco_commands=_switch_commands(STANDARD),
    ),
    PROTECT_CRITICAL: QoSProfile(
        name=PROTECT_CRITICAL,
        description="Congestion expected. Shield critical traffic, "
                    "lower non-essential traffic.",
        treatments={
            TrafficClass.CRITICAL: ClassTreatment(
                LEVEL_PROTECTED, "Protected high priority."),
            TrafficClass.NORMAL: ClassTreatment(
                LEVEL_STANDARD, "Standard treatment."),
            TrafficClass.NON_ESSENTIAL: ClassTreatment(
                LEVEL_REDUCED, "Reduced priority."),
        },
        cisco_commands=_switch_commands(PROTECT_CRITICAL),
    ),
    EMERGENCY: QoSProfile(
        name=EMERGENCY,
        description="Severe congestion expected. Maximum protection for "
                    "critical traffic, other traffic is limited.",
        treatments={
            TrafficClass.CRITICAL: ClassTreatment(
                LEVEL_MAXIMUM, "Maximum protection."),
            TrafficClass.NORMAL: ClassTreatment(
                LEVEL_CONTROLLED, "Controlled treatment."),
            TrafficClass.NON_ESSENTIAL: ClassTreatment(
                LEVEL_RESTRICTED, "Strongly restricted."),
        },
        cisco_commands=_switch_commands(EMERGENCY),
    ),
    SAFE_DEFAULT: QoSProfile(
        name=SAFE_DEFAULT,
        description="Conservative fallback for missing/invalid predictions. "
                    "Never restricts traffic because of missing data.",
        treatments={
            TrafficClass.CRITICAL: ClassTreatment(
                LEVEL_HIGH, "Normal high priority (kept safe)."),
            TrafficClass.NORMAL: ClassTreatment(
                LEVEL_STANDARD, "Standard treatment."),
            TrafficClass.NON_ESSENTIAL: ClassTreatment(
                LEVEL_STANDARD, "Standard treatment (no restriction)."),
        },
        cisco_commands=_switch_commands(SAFE_DEFAULT),
    ),
}


def get_profile(name: str) -> QoSProfile:
    """Return a profile by name, with a clear error if it does not exist."""
    if name not in PROFILES:
        known = ", ".join(PROFILES)
        raise KeyError(
            f"Unknown QoS profile '{name}'. Known profiles: {known}")
    return PROFILES[name]
