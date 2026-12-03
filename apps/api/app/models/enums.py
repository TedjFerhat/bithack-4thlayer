import enum
from sqlalchemy.dialects import postgresql


class PropertyUnitType(str, enum.Enum):
    UNIVERSITE = "universite"
    FACULTE = "faculte"
    BATIMENT = "batiment"
    BLOC = "bloc"
    ETAGE = "etage"
    LOCAL = "local"


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    N1 = "N1"
    N2 = "N2"
    N3 = "N3"
    N4 = "N4"


class RoomSpaceType(str, enum.Enum):
    AMPHITHEATRE = "amphitheatre"
    TD = "td"
    TP = "tp"
    LABO_PEDAGOGIQUE = "labo_pedagogique"
    REUNION = "reunion"
    VISIOCONFERENCE = "visioconference"
    ESPACE_SPORTIF = "espace_sportif"


class RoomStatus(str, enum.Enum):
    DISPONIBLE = "disponible"
    MAINTENANCE = "maintenance"


class ReservationUsageType(str, enum.Enum):
    COURS_REGULIER = "cours_regulier"
    EXAMEN = "examen"
    EVENEMENT = "evenement"
    REUNION = "reunion"
    USAGE_LIBRE = "usage_libre"


class ReservationStatus(str, enum.Enum):
    DEMANDEE = "demandee"
    CONFIRMEE = "confirmee"
    EN_ARBITRAGE = "en_arbitrage"
    REFUSEE = "refusee"
    ANNULEE = "annulee"


class ReservationSource(str, enum.Enum):
    UI = "UI"
    R2 = "R2"
    R6 = "R6"


class ArbitrageTriggerType(str, enum.Enum):
    PRIORITY_OVERRIDE = "priority_override"
    MAINTENANCE_BLOCK = "maintenance_block"


class ArbitrageStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class MaintenanceUrgency(str, enum.Enum):
    BASSE = "basse"
    MOYENNE = "moyenne"
    HAUTE = "haute"
    CRITIQUE = "critique"


class MaintenanceStatus(str, enum.Enum):
    DECLARE = "declare"
    PLANIFIE = "planifie"
    EN_COURS = "en_cours"
    RESOLU = "resolu"
    CLOTURE = "cloture"


class MaintenanceProviderType(str, enum.Enum):
    INTERNE = "interne"
    EXTERNE = "externe"


class R7BudgetStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class NotificationChannel(str, enum.Enum):
    IN_APP = "in_app"
    EMAIL = "email"
    SMS_MOCK = "sms_mock"


def _values(enum_cls: type[enum.Enum]) -> list[str]:
    return [member.value for member in enum_cls]


property_unit_type_enum = postgresql.ENUM(
    PropertyUnitType,
    name="property_unit_type",
    values_callable=_values,
    create_type=False,
)

user_role_enum = postgresql.ENUM(
    UserRole,
    name="user_role",
    values_callable=_values,
    create_type=False,
)

room_space_type_enum = postgresql.ENUM(
    RoomSpaceType,
    name="room_space_type",
    values_callable=_values,
    create_type=False,
)

room_status_enum = postgresql.ENUM(
    RoomStatus,
    name="room_status",
    values_callable=_values,
    create_type=False,
)

reservation_usage_type_enum = postgresql.ENUM(
    ReservationUsageType,
    name="reservation_usage_type",
    values_callable=_values,
    create_type=False,
)

reservation_status_enum = postgresql.ENUM(
    ReservationStatus,
    name="reservation_status",
    values_callable=_values,
    create_type=False,
)

reservation_source_enum = postgresql.ENUM(
    ReservationSource,
    name="reservation_source",
    values_callable=_values,
    create_type=False,
)

arbitrage_trigger_type_enum = postgresql.ENUM(
    ArbitrageTriggerType,
    name="arbitrage_trigger_type",
    values_callable=_values,
    create_type=False,
)

arbitrage_status_enum = postgresql.ENUM(
    ArbitrageStatus,
    name="arbitrage_status",
    values_callable=_values,
    create_type=False,
)

maintenance_urgency_enum = postgresql.ENUM(
    MaintenanceUrgency,
    name="maintenance_urgency",
    values_callable=_values,
    create_type=False,
)

maintenance_status_enum = postgresql.ENUM(
    MaintenanceStatus,
    name="maintenance_status",
    values_callable=_values,
    create_type=False,
)

maintenance_provider_type_enum = postgresql.ENUM(
    MaintenanceProviderType,
    name="maintenance_provider_type",
    values_callable=_values,
    create_type=False,
)

r7_budget_status_enum = postgresql.ENUM(
    R7BudgetStatus,
    name="r7_budget_status",
    values_callable=_values,
    create_type=False,
)

notification_channel_enum = postgresql.ENUM(
    NotificationChannel,
    name="notification_channel",
    values_callable=_values,
    create_type=False,
)
