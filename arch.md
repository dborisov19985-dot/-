# Архитектура приложения «Анализ схожести изображений»

Все диаграммы выполнены в нотации PlantUML.

---

## 1. Диаграмма компонентов (общий вид системы)

```plantuml
@startuml component_overview
skinparam componentStyle uml2
title Диаграмма компонентов системы

package "Браузер" as browser {
    [Веб-интерфейс\n(HTML/CSS/JS)] as ui
}

package "Django-приложение" as django {
    [config\n(настройки, маршрутизация)] as config
    [comparison.views\n(представления)] as views
    [comparison.forms\n(валидация форм)] as forms
    [comparison.models\n(ORM-модели)] as models
    [comparison.services\n(алгоритмы сравнения)] as services
}

package "Внешние библиотеки" as libs {
    [Pillow] as pillow
    [imagehash] as ihash
    [scikit-image] as skimage
    [OpenCV] as opencv
    [NumPy] as numpy
}

database "SQLite" as db
folder "media/uploads/" as media

ui --> config : HTTP-запросы
config --> views : маршрутизация URL
views --> forms : валидация загрузки
views --> services : запуск анализа
views --> models : сохранение результатов
models --> db : ORM-запросы
views --> media : сохранение файлов

services --> pillow : работа с изображениями
services --> ihash : перцептивное хеширование
services --> skimage : SSIM, MSE, PSNR
services --> opencv : гистограммы, ORB
services --> numpy : массивы пикселей
@enduml
```

---

## 2. Диаграмма пакетов (структура проекта)

```plantuml
@startuml package_structure
title Диаграмма пакетов проекта

package "image_comparison" as root {

    package "config" as cfg {
        [settings.py] as settings
        [urls.py] as cfg_urls
        [wsgi.py] as wsgi
    }

    package "comparison" as app {

        package "templates/comparison" as templates {
            [base.html]
            [index.html]
            [results.html]
            [history.html]
        }

        package "static/comparison" as statics {
            [css/style.css]
            [js/main.js]
        }

        package "tests" as tests {
            [test_services.py]
            [test_views.py]
        }

        [models.py] as models
        [views.py] as views
        [forms.py] as forms
        [services.py] as services
        [urls.py] as app_urls
        [admin.py] as admin
    }

    [manage.py]
}

cfg_urls --> app_urls : include()
views --> forms : использует
views --> services : вызывает
views --> models : читает/пишет
admin --> models : регистрация
@enduml
```

---

## 3. Диаграмма классов (домен)

```plantuml
@startuml class_diagram
title Диаграмма классов

class ComparisonResult <<Django Model>> {
    + id : BigAutoField
    + image1 : ImageField
    + image2 : ImageField
    + dhash_score : IntegerField
    + ssim_score : FloatField
    + mse_score : FloatField
    + psnr_score : FloatField [nullable]
    + histogram_score : FloatField
    + orb_score : FloatField
    + is_similar : BooleanField
    + created_at : DateTimeField
    --
    + __str__() : str
}

class ImageUploadForm <<Django Form>> {
    + image1 : ImageField
    + image2 : ImageField
    --
    + clean() : dict
}

class MethodResult <<dataclass>> {
    + name : str
    + score : float | None
    + unit : str
    + is_similar : bool
    + description : str
}

class ComparisonReport <<dataclass>> {
    + methods : list[MethodResult]
    + overall_similar : bool
    + similar_count : int
    + total_count : int
}

ComparisonReport "1" *-- "6" MethodResult : содержит

ImageUploadForm ..> ComparisonResult : данные\nформы → модель
@enduml
```

---

## 4. Диаграмма классов (сервисный слой и зависимости от библиотек)

```plantuml
@startuml services_classes
title Сервисный слой — функции и зависимости

class "services.py" as S <<модуль>> {
    + compare_dhash(img1, img2) : MethodResult
    + compare_ssim(img1, img2) : MethodResult
    + compare_mse(img1, img2) : MethodResult
    + compare_psnr(img1, img2) : MethodResult
    + compare_histogram(img1, img2) : MethodResult
    + compare_orb(img1, img2) : MethodResult
    + run_all_comparisons(img1, img2) : ComparisonReport
    --
    - _pil_to_cv2(img) : np.ndarray
    - _resize_to_match(img1, img2) : tuple
}

class MethodResult <<dataclass>> {
    + name : str
    + score : float | None
    + unit : str
    + is_similar : bool
    + description : str
}

class ComparisonReport <<dataclass>> {
    + methods : list[MethodResult]
    + overall_similar : bool
    + similar_count : int
    + total_count : int
}

package "Библиотеки" {
    class imagehash <<внешняя>> {
        + dhash(img) : ImageHash
    }
    class "skimage.metrics" as skimage <<внешняя>> {
        + structural_similarity()
        + mean_squared_error()
        + peak_signal_noise_ratio()
    }
    class cv2 <<внешняя>> {
        + calcHist()
        + compareHist()
        + ORB_create()
        + BFMatcher()
    }
    class PIL.Image <<внешняя>> {
        + open()
        + convert()
        + resize()
    }
}

S --> imagehash : dHash
S --> skimage : SSIM, MSE, PSNR
S --> cv2 : гистограммы, ORB
S --> PIL.Image : ввод изображений
S ..> MethodResult : создаёт
S ..> ComparisonReport : возвращает
@enduml
```

---

## 5. Диаграмма последовательности — загрузка и сравнение изображений

```plantuml
@startuml sequence_compare
title Последовательность: сравнение двух изображений

actor Пользователь as user
participant "Браузер\n(index.html)" as browser
participant "Django\nURL-маршрутизатор" as router
participant "views.index" as view
participant "ImageUploadForm" as form
participant "PIL.Image" as pil
participant "services\nrun_all_comparisons" as services
participant "ComparisonResult\n(ORM)" as model
database "SQLite" as db
participant "results.html\n(шаблон)" as template

user -> browser : загружает 2 изображения\nи нажимает «Сравнить»
browser -> router : POST / (multipart/form-data)
router -> view : вызов index(request)

view -> form : ImageUploadForm(request.POST,\nrequest.FILES)
form -> form : валидация файлов
form --> view : cleaned_data

view -> pil : Image.open(image1)
pil --> view : pil_img1
view -> pil : Image.open(image2)
pil --> view : pil_img2

view -> services : run_all_comparisons(\npil_img1, pil_img2)

group Выполнение 6 метрик
    services -> services : compare_dhash()
    services -> services : compare_ssim()
    services -> services : compare_mse()
    services -> services : compare_psnr()
    services -> services : compare_histogram()
    services -> services : compare_orb()
end

services -> services : подсчёт голосов\n(≥3 из 6 → схожи)
services --> view : ComparisonReport

view -> model : ComparisonResult.objects.create(...)
model -> db : INSERT
db --> model : ok
model --> view : result

view -> template : render(result, report)
template --> browser : HTML-страница\nс результатами
browser --> user : отображение вердикта\nи 6 карточек метрик
@enduml
```

---

## 6. Диаграмма последовательности — просмотр истории

```plantuml
@startuml sequence_history
title Последовательность: просмотр истории сравнений

actor Пользователь as user
participant "Браузер" as browser
participant "Django\nURL-маршрутизатор" as router
participant "views.history" as view
participant "ComparisonResult\n(ORM)" as model
database "SQLite" as db
participant "history.html\n(шаблон)" as template

user -> browser : переход на /history/
browser -> router : GET /history/
router -> view : вызов history(request)

view -> model : ComparisonResult\n.objects.all()[:20]
model -> db : SELECT ... ORDER BY\ncreated_at DESC LIMIT 20
db --> model : набор записей
model --> view : QuerySet

view -> template : render(results)
template --> browser : HTML-таблица
browser --> user : таблица с миниатюрами\nи оценками
@enduml
```

---

## 7. Диаграмма активности — полный жизненный цикл сравнения

```plantuml
@startuml activity_comparison
title Диаграмма активности: жизненный цикл сравнения

start

:Пользователь открывает главную страницу;

:Выбирает два изображения;

:Нажимает «Сравнить»;

:Браузер отправляет POST-запрос
с двумя файлами;

if (Форма валидна?) then (да)

    :Открытие изображений через PIL;

    fork
        :dHash\n(перцептивное хеширование);
    fork again
        :SSIM\n(структурное сходство);
    fork again
        :MSE\n(среднеквадратичная ошибка);
    fork again
        :PSNR\n(пиковое отношение\nсигнал/шум);
    fork again
        :Корреляция\nгистограмм;
    fork again
        :ORB\n(ключевые точки);
    end fork

    :Подсчёт голосов метрик;

    if (≥ 3 из 6 метрик\nуказывают на сходство?) then (да)
        :Вердикт: **Схожи**;
    else (нет)
        :Вердикт: **Различаются**;
    endif

    :Сохранение результата в БД;

    :Сохранение файлов в media/uploads/;

    :Отображение страницы результатов;

else (нет)

    :Отображение формы\nс ошибками валидации;

endif

stop
@enduml
```

---

## 8. Диаграмма активности — алгоритм голосования (мажоритарный вердикт)

```plantuml
@startuml activity_voting
title Алгоритм мажоритарного голосования

start

:Получение списка из\n6 объектов MethodResult;

:similar_count = 0;

repeat
    :Взять следующий MethodResult;
    if (is_similar == True?) then (да)
        :similar_count += 1;
    else (нет)
    endif
repeat while (есть ещё метрики?) is (да)
-> нет;

if (similar_count >= 3?) then (да)
    :overall_similar = True;
    #palegreen:Вердикт: **Изображения схожи**;
else (нет)
    :overall_similar = False;
    #salmon:Вердикт: **Изображения различаются**;
endif

:Формирование ComparisonReport;

stop
@enduml
```

---

## 9. Диаграмма состояний — жизненный цикл HTTP-запроса сравнения

```plantuml
@startuml state_request
title Состояния обработки запроса на сравнение

[*] --> ОжиданиеЗапроса

ОжиданиеЗапроса --> ОтображениеФормы : GET /
ОтображениеФормы --> [*] : ответ 200

ОжиданиеЗапроса --> ВалидацияФормы : POST /

ВалидацияФормы --> ОтображениеОшибок : форма невалидна
ОтображениеОшибок --> [*] : ответ 200

ВалидацияФормы --> ОткрытиеИзображений : форма валидна

ОткрытиеИзображений --> ВыполнениеАнализа : изображения загружены

state ВыполнениеАнализа {
    [*] --> dHash
    [*] --> SSIM
    [*] --> MSE
    [*] --> PSNR
    [*] --> Гистограммы
    [*] --> ORB
    dHash --> [*]
    SSIM --> [*]
    MSE --> [*]
    PSNR --> [*]
    Гистограммы --> [*]
    ORB --> [*]
}

ВыполнениеАнализа --> ФормированиеВердикта : все метрики рассчитаны

ФормированиеВердикта --> СохранениеВБД : вердикт определён

СохранениеВБД --> ОтображениеРезультата : запись создана

ОтображениеРезультата --> [*] : ответ 200
@enduml
```

---

## 10. Диаграмма развёртывания

```plantuml
@startuml deployment
title Диаграмма развёртывания

node "Клиентское устройство" as client {
    artifact "Браузер" as browser {
        artifact "HTML/CSS/JS" as frontend
    }
}

node "Сервер (localhost:8000)" as server {
    artifact "Django 6.0\n(WSGI)" as django {
        artifact "config/" as config
        artifact "comparison/" as comparison
    }

    artifact "Python 3.13" as python

    database "SQLite\n(db.sqlite3)" as sqlite

    folder "media/uploads/" as uploads

    artifact "Зависимости" as deps {
        artifact "Pillow 12"
        artifact "imagehash 4.3"
        artifact "scikit-image 0.26"
        artifact "OpenCV 4.13"
        artifact "NumPy 2.x"
    }
}

browser --> django : HTTP (порт 8000)
django --> sqlite : SQL-запросы
django --> uploads : чтение/запись файлов
django --> deps : импорт библиотек
python --> django : запуск приложения
@enduml
```

---

## 11. Диаграмма вариантов использования (Use Case)

```plantuml
@startuml use_cases
title Диаграмма вариантов использования

left to right direction

actor "Пользователь" as user
actor "Администратор" as admin

rectangle "Приложение «Анализ схожести изображений»" {
    usecase "Загрузить два изображения" as UC1
    usecase "Получить результат\nсравнения" as UC2
    usecase "Просмотреть\nисторию сравнений" as UC3
    usecase "Предпросмотр\nизображений" as UC4
    usecase "Управление данными\nчерез админ-панель" as UC5

    usecase "Вычислить dHash" as M1
    usecase "Вычислить SSIM" as M2
    usecase "Вычислить MSE" as M3
    usecase "Вычислить PSNR" as M4
    usecase "Вычислить корреляцию\nгистограмм" as M5
    usecase "Вычислить ORB" as M6
    usecase "Мажоритарное\nголосование" as M7
}

user --> UC1
user --> UC3
user --> UC4
UC1 --> UC2 : <<include>>

UC2 --> M1 : <<include>>
UC2 --> M2 : <<include>>
UC2 --> M3 : <<include>>
UC2 --> M4 : <<include>>
UC2 --> M5 : <<include>>
UC2 --> M6 : <<include>>
UC2 --> M7 : <<include>>

admin --> UC5
admin --|> user
@enduml
```

---

## 12. Диаграмма «сущность-связь» (ER)

```plantuml
@startuml er_diagram
title ER-диаграмма базы данных

entity "comparison_comparisonresult" as cr {
    * id : BIGINT <<PK>>
    --
    * image1 : VARCHAR(100)
    * image2 : VARCHAR(100)
    * dhash_score : INTEGER
    * ssim_score : REAL
    * mse_score : REAL
    psnr_score : REAL [nullable]
    * histogram_score : REAL
    * orb_score : REAL
    * is_similar : BOOLEAN
    * created_at : DATETIME
}

entity "django_session" as session {
    * session_key : VARCHAR(40) <<PK>>
    --
    * session_data : TEXT
    * expire_date : DATETIME
}

entity "auth_user" as authuser {
    * id : INTEGER <<PK>>
    --
    * username : VARCHAR(150)
    * password : VARCHAR(128)
    ...
}

entity "django_admin_log" as adminlog {
    * id : INTEGER <<PK>>
    --
    * action_time : DATETIME
    * object_id : TEXT
    * object_repr : VARCHAR(200)
    * action_flag : SMALLINT
    * change_message : TEXT
    * content_type_id : INTEGER <<FK>>
    * user_id : INTEGER <<FK>>
}

adminlog }|--|| authuser : user_id
note right of cr
    Основная таблица приложения.
    Хранит пути к загруженным
    изображениям, оценки 6 метрик
    и финальный вердикт.
end note
@enduml
```

---

## 13. Диаграмма объектов — пример результата сравнения

```plantuml
@startuml object_example
title Пример объектов при сравнении PNG и его JPEG-версии

object "report : ComparisonReport" as report {
    overall_similar = True
    similar_count = 5
    total_count = 6
}

object "m1 : MethodResult" as m1 {
    name = "dHash"
    score = 2
    unit = "бит"
    is_similar = True
}

object "m2 : MethodResult" as m2 {
    name = "SSIM"
    score = 0.9431
    unit = ""
    is_similar = True
}

object "m3 : MethodResult" as m3 {
    name = "MSE"
    score = 38.71
    unit = ""
    is_similar = True
}

object "m4 : MethodResult" as m4 {
    name = "PSNR"
    score = 32.25
    unit = "дБ"
    is_similar = True
}

object "m5 : MethodResult" as m5 {
    name = "Корреляция гистограмм"
    score = 0.9872
    unit = ""
    is_similar = True
}

object "m6 : MethodResult" as m6 {
    name = "ORB"
    score = 7.4
    unit = "%"
    is_similar = False
}

report *-- m1
report *-- m2
report *-- m3
report *-- m4
report *-- m5
report *-- m6
@enduml
```

---

## 14. Диаграмма потоков данных (Data Flow)

```plantuml
@startuml data_flow
title Диаграмма потоков данных

rectangle "Пользователь" as user #lightyellow

rectangle "Браузер" as browser {
    rectangle "Предпросмотр\n(FileReader JS)" as preview
    rectangle "HTML-форма\n(multipart)" as htmlform
}

rectangle "Django-сервер" as server {
    rectangle "Валидация\nформы" as validation
    rectangle "Открытие\nPIL.Image" as opener

    rectangle "Методы сравнения" as methods {
        rectangle "dHash" as f1
        rectangle "SSIM" as f2
        rectangle "MSE" as f3
        rectangle "PSNR" as f4
        rectangle "Гистограммы" as f5
        rectangle "ORB" as f6
    }

    rectangle "Мажоритарное\nголосование" as voting
    rectangle "Сохранение\nв БД" as saving
    rectangle "Рендеринг\nшаблона" as rendering
}

database "SQLite" as db
folder "media/" as media

user --> htmlform : два файла\nизображений
htmlform --> preview : локальный\nпредпросмотр
htmlform --> validation : POST-запрос
validation --> opener : валидные файлы
opener --> methods : PIL.Image × 2

f1 --> voting : MethodResult
f2 --> voting : MethodResult
f3 --> voting : MethodResult
f4 --> voting : MethodResult
f5 --> voting : MethodResult
f6 --> voting : MethodResult

voting --> saving : ComparisonReport
saving --> db : INSERT (оценки + вердикт)
saving --> media : файлы изображений
saving --> rendering : result + report
rendering --> user : HTML-страница\nс результатами
@enduml
```

---

## 15. Диаграмма последовательности — предпросмотр изображений (JavaScript)

```plantuml
@startuml sequence_preview
title Предпросмотр изображения на клиенте

actor Пользователь as user
participant "input[type=file]" as input
participant "main.js" as js
participant "FileReader" as reader
participant "DOM\n(upload-placeholder)" as dom

user -> input : выбирает файл
input -> js : событие change
js -> js : получение file из input.files[0]
js -> reader : new FileReader()
js -> reader : readAsDataURL(file)
reader -> reader : чтение файла
reader -> js : событие onload\n(e.target.result = data URL)
js -> dom : innerHTML = '<img src="...">'
js -> dom : classList.add('has-preview')
dom -> user : отображение миниатюры
@enduml
```

---

## 16. Диаграмма — карта навигации (переходы между страницами)

```plantuml
@startuml sitemap
title Карта навигации

state "Главная страница\n(Сравнить)\n/" as index
state "Результаты\nсравнения" as results
state "История\n/history/" as history
state "Админ-панель\n/admin/" as admin

[*] --> index : открытие\nприложения

index --> results : POST\n(два изображения)
results --> index : кнопка\n«Новое сравнение»
results --> history : кнопка\n«История»

index --> history : навигация\n(меню)
history --> index : навигация\n(меню)

index --> admin : ввод URL
history --> admin : ввод URL
@enduml
```

---

## 17. Диаграмма — обзор методов сравнения (MindMap)

```plantuml
@startmindmap methods_mindmap
title Методы анализа схожести изображений

* Анализ схожести
** Пиксельные методы
*** MSE
**** Среднеквадратичная ошибка
**** Порог: ≤ 500
**** Требует одинаковый размер
*** PSNR
**** Пиковое отношение сигнал/шум
**** Порог: ≥ 25 дБ
**** ∞ при идентичных
*** SSIM
**** Структурное сходство
**** Порог: ≥ 0.75
**** Учитывает яркость, контраст, структуру
** Перцептивные методы
*** dHash
**** Перцептивное хеширование
**** Порог: ≤ 10 бит
**** Устойчив к масштабированию
** Статистические методы
*** Корреляция гистограмм
**** Сравнение цветовых распределений
**** Порог: ≥ 0.7
**** Не зависит от размера
** Методы на ключевых точках
*** ORB
**** Детектор + дескриптор
**** Порог: ≥ 10% совпадений
**** BFMatcher (Хэмминг, crossCheck)
@endmindmap
```

---

## 18. Диаграмма — зависимости Python-пакетов

```plantuml
@startuml dependencies
title Граф зависимостей Python-пакетов

package "Проект" as project {
    [image-comparison]
}

package "Прямые зависимости" as direct {
    [Django 6.0] as django
    [Pillow 12] as pillow
    [imagehash 4.3] as ihash
    [scikit-image 0.26] as skimage
    [opencv-python 4.13] as opencv
    [NumPy 2.x] as numpy
}

package "Транзитивные зависимости" as transitive {
    [asgiref] as asgiref
    [sqlparse] as sqlparse
    [scipy] as scipy
    [networkx] as networkx
    [imageio] as imageio
    [PyWavelets] as pywt
    [tifffile] as tiff
    [lazy-loader] as lazy
    [packaging] as packaging
}

[image-comparison] --> django
[image-comparison] --> pillow
[image-comparison] --> ihash
[image-comparison] --> skimage
[image-comparison] --> opencv
[image-comparison] --> numpy

django --> asgiref
django --> sqlparse
ihash --> pillow
ihash --> numpy
skimage --> numpy
skimage --> scipy
skimage --> networkx
skimage --> imageio
skimage --> pywt
skimage --> tiff
skimage --> lazy
skimage --> packaging
opencv --> numpy
scipy --> numpy
@enduml
```

---

## 19. Диаграмма временной последовательности (Timing) — этапы обработки запроса

```plantuml
@startuml timing
title Этапы обработки запроса на сравнение (оценка)

concise "Браузер" as B
concise "Валидация" as V
concise "PIL" as P
concise "Анализ (6 метрик)" as A
concise "БД" as D
concise "Рендеринг" as R

@0
B is "Отправка запроса"
V is {hidden}
P is {hidden}
A is {hidden}
D is {hidden}
R is {hidden}

@50
B is "Ожидание"
V is "Проверка формы"

@80
V is {hidden}
P is "Открытие изображений"

@120
P is {hidden}
A is "Выполнение 6 метрик"

@320
A is {hidden}
D is "Запись в БД"

@350
D is {hidden}
R is "Генерация HTML"

@400
R is {hidden}
B is "Отображение результата"

@500
B is {hidden}
@enduml
```

---

## 20. Диаграмма — структура шаблонов (наследование)

```plantuml
@startuml template_inheritance
title Иерархия шаблонов Django

class "base.html" as base <<шаблон>> {
    Общий макет страницы
    --
    Шапка (логотип + навигация)
    ~~block content~~
    Подвал (копирайт)
    --
    Подключение style.css
    Подключение main.js
}

class "index.html" as index <<шаблон>> {
    Форма загрузки
    --
    Заголовок + подзаголовок
    Сетка из 2 карточек загрузки
    Кнопка «Сравнить»
}

class "results.html" as results <<шаблон>> {
    Результаты сравнения
    --
    Сетка: 2 изображения
    Блок вердикта (зелёный/красный)
    6 карточек метрик в сетке
    Кнопки навигации
}

class "history.html" as history <<шаблон>> {
    История сравнений
    --
    Таблица: миниатюры +
    оценки + вердикт + дата
    Состояние «пусто»
}

base <|-- index : extends
base <|-- results : extends
base <|-- history : extends
@enduml
```

---

## 21. Диаграмма — маршрутизация URL

```plantuml
@startuml url_routing
title Маршрутизация URL-запросов

rectangle "Входящий HTTP-запрос" as req #lightyellow

rectangle "config/urls.py" as root {
    rectangle "path('admin/', ...)" as admin_path
    rectangle "path('', include(\n'comparison.urls'))" as include_path
}

rectangle "comparison/urls.py" as app {
    rectangle "path('', views.index)" as index_path
    rectangle "path('history/',\nviews.history)" as history_path
}

rectangle "django.contrib.admin" as admin_view
rectangle "views.index()" as index_view
rectangle "views.history()" as history_view

req --> root

root --> admin_path : /admin/*
root --> include_path : /*

admin_path --> admin_view

include_path --> app
app --> index_path : /
app --> history_path : /history/

index_path --> index_view
history_path --> history_view

note right of index_view
    GET → форма загрузки
    POST → анализ и результаты
end note

note right of history_view
    GET → последние
    20 сравнений
end note
@enduml
```

---

## 22. Диаграмма — архитектурные слои (Layered Architecture)

```plantuml
@startuml layers
title Слоистая архитектура приложения

skinparam packageStyle frame

package "Слой представления" as presentation #E3F2FD {
    [Шаблоны (HTML)] as templates
    [Статика (CSS/JS)] as statics
}

package "Слой контроллеров" as controllers #FFF3E0 {
    [views.py\n(обработка запросов)] as views
    [forms.py\n(валидация данных)] as forms
    [urls.py\n(маршрутизация)] as urls
}

package "Слой бизнес-логики" as business #E8F5E9 {
    [services.py\n(алгоритмы сравнения)] as services
    [MethodResult\nComparisonReport] as dtos
}

package "Слой данных" as data #FCE4EC {
    [models.py\n(Django ORM)] as models
    [SQLite\n(db.sqlite3)] as sqlite
    [Файловое хранилище\n(media/uploads/)] as files
}

presentation --> controllers : HTTP-запросы
controllers --> business : вызов анализа
controllers --> data : чтение/запись
business --> data : нет прямой\nзависимости
business ..> dtos : создаёт

note right of business
    Сервисный слой
    не зависит от Django.
    Чистые функции,
    легко тестировать.
end note
@enduml
```
