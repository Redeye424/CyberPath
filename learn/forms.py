from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from . import catalog
from .sharing import MAX_URL_LENGTH, WebhookError, validate_webhook_url


class SignupForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username",)


class ConnectionForm(forms.Form):
    course = forms.ChoiceField(label="Share progress from")
    webhook_url = forms.CharField(
        label="Streak progress link",
        max_length=MAX_URL_LENGTH,
        widget=forms.TextInput(attrs={"placeholder": "https://your-streak-site/todos/hook/…", "autocomplete": "off"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].choices = [("", "All courses together")] + [
            (c["slug"], c["title"]) for c in catalog.courses()
        ]

    def clean_webhook_url(self):
        try:
            url, _ip = validate_webhook_url(
                self.cleaned_data["webhook_url"],
                allow_private=settings.CYBERPATH_ALLOW_PRIVATE_WEBHOOKS,
            )
        except WebhookError as error:
            raise forms.ValidationError(str(error))
        return url
