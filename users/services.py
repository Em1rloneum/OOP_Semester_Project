"""Account set-up for new users."""

from tracker.models import Account, CashAccount, set_user_base_currency


class UserOnboarding:
    """Prepares a newly registered user so the app is useful straight away."""

    STARTER_ACCOUNT_NAME = "Wallet"

    def __init__(self, user, *, base_currency: str = Account.Currency.USD):
        self.user = user
        self.base_currency = base_currency or Account.Currency.USD

    def run(self) -> None:
        set_user_base_currency(self.user, self.base_currency)
        self.create_starter_account()

    def create_starter_account(self) -> CashAccount:
        account, _ = CashAccount.objects.get_or_create(
            owner=self.user,
            name=self.STARTER_ACCOUNT_NAME,
            defaults={"currency": self.base_currency},
        )
        return account
