from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Item, Release

User = get_user_model()


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = UserCreationForm.Meta.fields + ("email",)


class ReleaseCreationForm(forms.ModelForm):
    class Meta:
        model = Release
        exclude = ["release_id"]
        labels = {
            "title": "Title",
            "genre": "Genre",
            "year": "Year",
            "artist": "Artist",
            "label": "Label",
        }


class CopyForm(forms.ModelForm):
    """Adds a copy of a release to the user's collection."""

    class Meta:
        model = Item
        fields = ["physical_format"]
        labels = {"physical_format": "Physical format of copy"}


class SellItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ["price", "condition"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["price"].required = True
        self.fields["condition"].required = True


class PlaceOrderForm(forms.Form):
    shipping_address = forms.CharField(
        max_length=50,
        label="Shipping address",
        widget=forms.TextInput(attrs={"placeholder": "Enter your shipping address"}),
    )
