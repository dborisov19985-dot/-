from django import forms


class ImageUploadForm(forms.Form):
    image1 = forms.ImageField(
        label='Изображение 1',
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'class': 'file-input',
            'id': 'file-input-1',
        }),
    )
    image2 = forms.ImageField(
        label='Изображение 2',
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'class': 'file-input',
            'id': 'file-input-2',
        }),
    )
