from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext
from django.views.generic import CreateView, TemplateView

from tracker.forms import BaseCurrencyForm
from tracker.models import get_user_base_currency

from .forms import LoginForm, RegisterForm
from .services import UserOnboarding


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("dashboard")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        base_currency = form.cleaned_data["base_currency"]
        UserOnboarding(self.object, base_currency=base_currency).run()
        login(self.request, self.object)
        messages.success(
            self.request,
            gettext(
                "Welcome, %(name)s! We created a “Wallet” cash account in %(currency)s to get you started."
            )
            % {"name": self.object.first_name, "currency": base_currency},
        )
        return response


class SignInView(LoginView):
    form_class = LoginForm
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        messages.success(
            self.request, gettext("Welcome back, %(name)s!") % {"name": user.get_short_name() or user.username}
        )
        return super().form_valid(form)


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "users/profile.html"


class SettingsView(LoginRequiredMixin, TemplateView):
    template_name = "users/settings.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        base_currency = get_user_base_currency(self.request.user)
        context["base_currency"] = base_currency
        context["base_currency_form"] = BaseCurrencyForm(initial={"base_currency": base_currency})
        return context
