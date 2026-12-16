from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from tracker.forms import SearchableSelect, StyledFormMixin
from tracker.models import Account

User = get_user_model()


class RegisterForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(max_length=150, label=_("Your name"))
    email = forms.EmailField(label=_("Email"), help_text=_("Used only to identify your account."))
    base_currency = forms.ChoiceField(
        choices=Account.Currency.choices,
        required=False,
        initial=Account.Currency.USD,
        label=_("Standard currency"),
        widget=SearchableSelect,
        help_text=_("Choose your standard currency when creating your account. You can change it later in Settings."),
    )

    class Meta:
        model = User
        fields = ["first_name", "username", "email"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(gettext("An account with this email already exists."))
        return email

    def clean_base_currency(self):
        return self.cleaned_data.get("base_currency") or Account.Currency.USD


class LoginForm(StyledFormMixin, AuthenticationForm):
    pass
