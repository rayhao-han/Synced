from app import db, bcrypt
from flask_login import UserMixin
from datetime import datetime, timezone


class User(UserMixin, db.Model):
    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(64),  unique=True, nullable=False)
    # email + password are null for guest accounts (joined via link, name only)
    email         = db.Column(db.String(120), unique=True, nullable=True)
    first_name    = db.Column(db.String(64),  nullable=False)
    last_name     = db.Column(db.String(64),  nullable=False)
    password_hash = db.Column(db.String(256), nullable=True)
    is_guest      = db.Column(db.Boolean, nullable=False, default=False)
    phone_number  = db.Column(db.String(20),  nullable=True)
    chip_balance       = db.Column(db.Integer,  nullable=False, default=1000)
    leaderboard_opt_in = db.Column(db.Boolean, nullable=False, default=False)
    # appearance — equipped theme + chip-unlocked themes (JSON list of names)
    theme              = db.Column(db.String(20), nullable=True)
    unlocked_themes    = db.Column(db.Text, nullable=False, default='[]')
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    reset_token         = db.Column(db.String(64), nullable=True, unique=True, index=True)
    reset_token_expires = db.Column(db.DateTime(timezone=True), nullable=True)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        if not self.password_hash:  # guests have no password
            return False
        return bcrypt.check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f"<User {self.username}>"


class Event(db.Model):
    id           = db.Column(db.Integer, primary_key=True)
    organizer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    code         = db.Column(db.String(6),   unique=True, nullable=False)
    name         = db.Column(db.String(120), nullable=False)
    location     = db.Column(db.String(120), default='')
    details      = db.Column(db.Text,        default='')

    # 'days' (specific date range), 'week' (recurring days of the week), or
    # 'day_times' (Phase 4 zoom child: time grid bound to ONE concrete date)
    event_type   = db.Column(db.String(10), nullable=False)

    # day_times children point at the days-mode event they zoom into
    parent_event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=True)

    # only used when event_type == 'days'
    date_from    = db.Column(db.Date, nullable=True)
    date_to      = db.Column(db.Date, nullable=True)

    # only used when event_type == 'week'
    days_of_week = db.Column(db.String(20), nullable=True)  # stored as "0,2,4" etc.
    time_from    = db.Column(db.Time, nullable=True)
    time_to      = db.Column(db.Time, nullable=True)

    # slot size for time grids (15/30/60 min) — immutable after creation, because
    # availability slot keys are indexed at this resolution; pre-granularity
    # events were painted at 15-minute slots (migration backfills 15)
    slot_minutes = db.Column(db.Integer, nullable=False, default=30)

    # set when the organizer locks in the final time — final_slot_key uses the
    # same format as availability keys, so it's interpreted with slot_minutes
    final_slot_key         = db.Column(db.String(20), nullable=True)
    final_duration_minutes = db.Column(db.Integer, nullable=True)  # times grids only
    finalized_at           = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at        = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_activity_at  = db.Column(db.DateTime(timezone=True), nullable=True)

    # who made this event
    organizer      = db.relationship('User', backref='owned_events')

    # everyone in the event (organiser included) — deleting the event cleans up members too
    members        = db.relationship('EventMember',  backref='event', cascade='all, delete-orphan')

    # selected heatmap slots — deleting the event wipes these too
    availabilities = db.relationship('Availability', backref='event', cascade='all, delete-orphan')

    # in-app notifications about this event — cleaned up with the event
    notifications  = db.relationship('Notification', backref='event', cascade='all, delete-orphan')

    # zoom children — deleting the parent deletes its time-finder too
    children = db.relationship('Event',
                               backref=db.backref('parent', remote_side='Event.id'),
                               cascade='all, delete-orphan', single_parent=True)

    def __repr__(self):
        return f"<Event {self.code} '{self.name}'>"


class EventMember(db.Model):
    # tracks who's in which event — one row per user per event
    id        = db.Column(db.Integer, primary_key=True)
    event_id  = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    user_id   = db.Column(db.Integer, db.ForeignKey('user.id'),  nullable=False)
    joined_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # can't join the same event twice; index user_id for home page lookups
    __table_args__ = (
        db.UniqueConstraint('event_id', 'user_id'),
        db.Index('ix_eventmember_user_id', 'user_id'),
    )

    def __repr__(self):
        return f"<EventMember event={self.event_id} user={self.user_id}>"


class Group(db.Model):
    # persistent friend circle — invite the whole group to an event at once
    id         = db.Column(db.Integer, primary_key=True)
    owner_id   = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name       = db.Column(db.String(80), nullable=False)
    code       = db.Column(db.String(6), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    owner   = db.relationship('User', backref='owned_groups')
    members = db.relationship('GroupMember', backref='group', cascade='all, delete-orphan')

    def __repr__(self):
        return f"<Group {self.code} '{self.name}'>"


class GroupMember(db.Model):
    id        = db.Column(db.Integer, primary_key=True)
    group_id  = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    user_id   = db.Column(db.Integer, db.ForeignKey('user.id'),  nullable=False)
    joined_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship('User')  # for member-name display

    __table_args__ = (
        db.UniqueConstraint('group_id', 'user_id'),
        db.Index('ix_groupmember_user_id', 'user_id'),
    )

    def __repr__(self):
        return f"<GroupMember group={self.group_id} user={self.user_id}>"


class Notification(db.Model):
    # one row per user per notification — rendered in the bell dropdown
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id'),  nullable=False)
    event_id   = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=True)
    message    = db.Column(db.String(255), nullable=False)
    url        = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    read_at    = db.Column(db.DateTime(timezone=True), nullable=True)

    __table_args__ = (db.Index('ix_notification_user_id', 'user_id'),)

    def __repr__(self):
        return f"<Notification user={self.user_id} '{self.message[:30]}'>"


class Availability(db.Model):
    # one row per selected slot per user per event
    id       = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    user_id  = db.Column(db.Integer, db.ForeignKey('user.id'),  nullable=False)
    slot_key = db.Column(db.String(20), nullable=False)  # "YYYY-MM-DD" or "dayIndex-absoluteSlot"

    # index event_id for fast heatmap queries
    __table_args__ = (
        db.UniqueConstraint('event_id', 'user_id', 'slot_key'),
        db.Index('ix_availability_event_id', 'event_id'),
    )

    def __repr__(self):
        return f"<Availability event={self.event_id} user={self.user_id} slot={self.slot_key}>"
