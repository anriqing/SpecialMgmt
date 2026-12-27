from django.contrib import admin

from .models import ActivityLog, Attachment, Goal, Initiative, Meeting, Membership, Task

admin.site.register(Initiative)
admin.site.register(Membership)
admin.site.register(Goal)
admin.site.register(Meeting)
admin.site.register(Task)
admin.site.register(Attachment)
admin.site.register(ActivityLog)
