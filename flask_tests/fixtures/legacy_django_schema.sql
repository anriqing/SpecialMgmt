-- Minimal legacy Django schema + sample rows for Flask migration tests.
CREATE TABLE accounts_user (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    password VARCHAR(128) NOT NULL,
    last_login DATETIME NULL,
    is_superuser BOOL NOT NULL,
    username VARCHAR(150) NOT NULL UNIQUE,
    first_name VARCHAR(150) NOT NULL,
    last_name VARCHAR(150) NOT NULL,
    email VARCHAR(254) NOT NULL,
    is_staff BOOL NOT NULL,
    is_active BOOL NOT NULL,
    date_joined DATETIME NOT NULL,
    display_name VARCHAR(150) NOT NULL,
    name VARCHAR(150) NOT NULL,
    department VARCHAR(200) NOT NULL,
    is_ldap BOOL NOT NULL
);
CREATE TABLE django_content_type (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_label VARCHAR(100) NOT NULL,
    model VARCHAR(100) NOT NULL
);
CREATE TABLE initiatives_initiative (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(200) NOT NULL,
    background TEXT NOT NULL,
    start_date DATE NULL,
    end_date DATE NULL,
    is_archived BOOL NOT NULL,
    created_by_id BIGINT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE TABLE initiatives_membership (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    initiative_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    role VARCHAR(20) NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE initiatives_goal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    initiative_id BIGINT NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    created_by_id BIGINT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE TABLE initiatives_meeting (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    initiative_id BIGINT NOT NULL,
    title VARCHAR(200) NOT NULL,
    held_at DATETIME NOT NULL,
    location VARCHAR(200) NOT NULL,
    host_id BIGINT NULL,
    other_attendees TEXT NOT NULL,
    content TEXT NOT NULL,
    conclusions TEXT NOT NULL,
    created_by_id BIGINT NOT NULL,
    updated_by_id BIGINT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE TABLE initiatives_meeting_attendees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL
);
CREATE TABLE initiatives_task (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    initiative_id BIGINT NOT NULL,
    kind VARCHAR(20) NOT NULL,
    goal_id BIGINT NULL,
    meeting_id BIGINT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    assignee_id BIGINT NULL,
    status VARCHAR(20) NOT NULL,
    progress INTEGER NOT NULL,
    priority VARCHAR(10) NOT NULL,
    due_date DATE NULL,
    created_by_id BIGINT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    completed_at DATETIME NULL,
    overdue_reminded_on DATE NULL
);
CREATE TABLE initiatives_task_watchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL
);
CREATE TABLE initiatives_taskreminder (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id BIGINT NOT NULL,
    offset_minutes INTEGER NULL,
    remind_at DATETIME NULL,
    sent_at DATETIME NULL,
    created_by_id BIGINT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE initiatives_taskcomment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id BIGINT NOT NULL,
    author_id BIGINT NULL,
    parent_id BIGINT NULL,
    content TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE TABLE initiatives_attachment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_type_id BIGINT NOT NULL,
    object_id BIGINT NOT NULL,
    file VARCHAR(255) NOT NULL,
    original_name VARCHAR(255) NOT NULL,
    size BIGINT NOT NULL,
    mime_type VARCHAR(200) NOT NULL,
    uploaded_by_id BIGINT NOT NULL,
    is_image BOOL NULL,
    width INTEGER NULL,
    height INTEGER NULL,
    thumbnail VARCHAR(255) NOT NULL,
    uploaded_at DATETIME NOT NULL
);
CREATE TABLE initiatives_activitylog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    initiative_id BIGINT NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id BIGINT NOT NULL,
    actor_id BIGINT NULL,
    action VARCHAR(50) NOT NULL,
    summary VARCHAR(255) NOT NULL,
    changes TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE django_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, app VARCHAR(255), name VARCHAR(255));
CREATE TABLE django_session (session_key VARCHAR(40) PRIMARY KEY, session_data TEXT, expire_date DATETIME);
CREATE TABLE auth_group (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(150));
INSERT INTO django_migrations (app, name) VALUES ('initiatives', '0001_initial');
INSERT INTO auth_group (name) VALUES ('ignored-group');

INSERT INTO accounts_user (id, password, last_login, is_superuser, username, first_name, last_name, email, is_staff, is_active, date_joined, display_name, name, department, is_ldap) VALUES
(1, 'pbkdf2_sha256$260000$salt1$hashadmin=', '2026-11-01 08:30:00', 1, 'admin', '', '', 'admin@example.com', 1, 1, '2026-01-01 00:00:00', '管理员', '管理员', '信息部', 0),
(2, 'pbkdf2_sha256$260000$salt2$hashowner=', NULL, 0, 'owner', '', '', 'owner@example.com', 0, 1, '2026-01-02 00:00:00', '负责人', '负责人', '研发一部', 0),
(3, 'pbkdf2_sha256$260000$salt3$hashmember=', NULL, 0, 'member', '', '', 'member@example.com', 0, 1, '2026-01-03 00:00:00', '成员', '成员', '测试部', 0),
(4, '!ldap-unusable', NULL, 0, 'ldapuser', '', '', 'ldap@example.com', 0, 1, '2026-01-04 00:00:00', 'LDAP 成员', 'LDAP 成员', '研发二部', 1);

INSERT INTO django_content_type (id, app_label, model) VALUES
(1, 'initiatives', 'initiative'),
(2, 'initiatives', 'meeting'),
(3, 'initiatives', 'task'),
(4, 'initiatives', 'taskcomment'),
(5, 'initiatives', 'activitylog');

INSERT INTO initiatives_initiative (id, name, background, start_date, end_date, is_archived, created_by_id, created_at, updated_at) VALUES
(1, '旧库迁移专项', '从 Django 旧库迁移', '2026-01-01', '2026-12-31', 0, 1, '2026-01-05 09:00:00', '2026-01-06 09:00:00');

INSERT INTO initiatives_membership (id, initiative_id, user_id, role, created_at) VALUES
(1, 1, 2, 'owner', '2026-01-05 09:01:00'),
(2, 1, 3, 'member', '2026-01-05 09:02:00');

INSERT INTO initiatives_goal (id, initiative_id, title, description, sort_order, created_by_id, created_at, updated_at) VALUES
(1, 1, '迁移目标', '验证目标迁移', 1, 2, '2026-01-05 09:03:00', '2026-01-05 09:03:00');

INSERT INTO initiatives_meeting (id, initiative_id, title, held_at, location, host_id, other_attendees, content, conclusions, created_by_id, updated_by_id, created_at, updated_at) VALUES
(1, 1, '启动会', '2026-01-07 10:00:00', '3楼会议室', 2, '外部顾问', '会议正文', '会议结论', 2, 2, '2026-01-07 10:30:00', '2026-01-07 10:30:00');

INSERT INTO initiatives_meeting_attendees (meeting_id, user_id) VALUES (1, 2), (1, 3);

INSERT INTO initiatives_task (id, initiative_id, kind, goal_id, meeting_id, title, description, assignee_id, status, progress, priority, due_date, created_by_id, created_at, updated_at, completed_at, overdue_reminded_on) VALUES
(1, 1, 'subgoal', 1, NULL, '迁移任务一', '任务描述', 3, 'in_progress', 60, 'high', '2026-02-01', 2, '2026-01-08 09:00:00', '2026-01-09 09:00:00', NULL, NULL),
(2, 1, 'leftover', NULL, 1, '遗留事项一', '', 2, 'done', 100, 'medium', '2026-01-20', 2, '2026-01-08 09:05:00', '2026-01-10 09:05:00', '2026-01-10 09:05:00', '2026-01-19');

INSERT INTO initiatives_task_watchers (task_id, user_id) VALUES (1, 2), (1, 3);

INSERT INTO initiatives_taskreminder (id, task_id, offset_minutes, remind_at, sent_at, created_by_id, created_at) VALUES
(1, 1, 1440, NULL, NULL, 2, '2026-01-08 09:10:00'),
(2, 1, NULL, '2026-01-31 09:00:00', NULL, 2, '2026-01-08 09:11:00');

INSERT INTO initiatives_taskcomment (id, task_id, author_id, parent_id, content, created_at, updated_at) VALUES
(1, 1, 2, NULL, '根评论', '2026-01-08 10:00:00', '2026-01-08 10:00:00'),
(2, 1, 3, 1, '回复评论', '2026-01-08 10:05:00', '2026-01-08 10:05:00');

INSERT INTO initiatives_attachment (id, content_type_id, object_id, file, original_name, size, mime_type, uploaded_by_id, is_image, width, height, thumbnail, uploaded_at) VALUES
(1, 3, 1, 'attachments/2026/01/demo.png', 'demo.png', 1234, 'image/png', 2, NULL, 640, 480, 'attachments/thumbnails/2026/01/demo.png', '2026-01-08 11:00:00'),
(2, 4, 1, 'attachments/2026/01/note.txt', 'note.txt', 10, 'text/plain', 3, 0, NULL, NULL, '', '2026-01-08 11:05:00');

INSERT INTO initiatives_activitylog (id, initiative_id, entity_type, entity_id, actor_id, action, summary, changes, note, created_at) VALUES
(1, 1, 'task', 1, 3, 'progress_updated', '更新任务「迁移任务一」进展', '[{"field": "进度", "old": "0%", "new": "60%"}]', '迁移备注', '2026-01-09 09:00:00'),
(2, 1, 'initiative', 1, 1, 'created', '创建专项', '[]', '', '2026-01-05 09:00:00');
