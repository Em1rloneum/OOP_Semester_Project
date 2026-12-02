"""Account set-up for new users."""

from tracker.models import CashAccount


class UserOnboarding:
    """Prepares a newly registered user so the app is useful straight away."""

    STARTER_ACCOUNT_NAME = "Wallet"

    def __init__(self, user):
        self.user = user

    def run(self) -> None:
        self.create_starter_account()

    def create_starter_account(self) -> CashAccount:
        account, _ = CashAccount.objects.get_or_create(
            owner=self.user, name=self.STARTER_ACCOUNT_NAME
        )
        return account
