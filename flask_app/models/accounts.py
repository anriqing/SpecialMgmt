"""Account models."""

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from flask_app.extensions import db
from flask_app.models.common import Role, utcnow


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False, default="!")
    first_name = db.Column(db.String(150), nullable=False, default="")
    last_name = db.Column(db.String(150), nullable=False, default="")
    email = db.Column(db.String(254), nullable=False, default="")
    is_staff = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_superuser = db.Column(db.Boolean, nullable=False, default=False)
    last_login = db.Column(db.DateTime, nullable=True)
    date_joined = db.Column(db.DateTime, nullable=False, default=utcnow)
    display_name = db.Column(db.String(150), nullable=False, default="")
    name = db.Column(db.String(150), nullable=False, default="")
    department = db.Column(db.String(200), nullable=False, default="")
    is_ldap = db.Column(db.Boolean, nullable=False, default=False)

    memberships = db.relationship(
        "Membership",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def label(self) -> str:
        return self.name or self.display_name or self.username

    def set_password(self, raw_password: str) -> None:
        self.password = generate_password_hash(raw_password)

    def set_unusable_password(self) -> None:
        self.password = "!"

    def has_usable_password(self) -> bool:
        return bool(self.password) and not self.password.startswith("!")

    def check_password(self, raw_password: str) -> bool:
        from flask_app.services.accounts import verify_password

        return verify_password(self, raw_password)

    def __str__(self) -> str:
        return self.label

    def has_role_in(self, initiative_id: int):
        for membership in self.memberships:
            if membership.initiative_id == initiative_id:
                return membership.role
        return None
