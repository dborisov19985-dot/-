document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.file-input').forEach(function (input) {
        input.addEventListener('change', function () {
            var file = this.files[0];
            if (!file) return;

            var num = this.id.replace('file-input-', '');
            var area = document.getElementById('preview-area-' + num);
            var reader = new FileReader();

            reader.onload = function (e) {
                area.innerHTML = '<img src="' + e.target.result + '" alt="Предпросмотр">';
                area.classList.add('has-preview');
            };
            reader.readAsDataURL(file);
        });
    });
});
