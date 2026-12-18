"""English and Ukrainian teaching phrases grouped by their role in each direction."""

TOPICS = {
    "data-science": {
        "data science": (
            "data science", "наука про дані", "data mining", "інтелектуальний аналіз даних", "науки про дані",
            "інтелектуального аналізу даних", "knowledge discovery",
        ),
        "machine learning": (
            "machine learning", "машинне навчання", "машинного навчання", "deep learning", "глибоке навчання",
            "глибокого навчання", "statistical learning", "neural network", "neural networks",
            "convolutional neural", "reinforcement learning", "нейронні мережі", "нейронних мереж",
            "нейромережеві системи", "нейромережевих систем", "scikit learn", "random forest",
            "random forests", "classification modeling", "clustering algorithms", "backpropagation",
            "cnn training", "ann training", "transfer learning", "model hyperparameter tuning",
            "temporal difference learning", "навчання з підкріпленням", "нейронної мережі",
            "нейронних мережах", "згорткові нейронні мережі", "машинному навчанні", "навчання нейромереж",
        ),
        "data analysis": (
            "data analysis", "data analytics", "аналіз даних", "business intelligence",
            "predictive analytics", "exploratory data analysis", "аналізу даних", "аналізувати дані",
            "аналітика даних", "аналітики даних", "exploratory analysis", "power bi", "описовий аналіз даних",
        ),
        "data preparation": (
            "data preprocessing", "data cleaning", "pandas", "feature engineering", "feature extraction",
            "попередня обробка даних", "tabular data processing", "missing values", "data augmentation",
            "clean data", "очищення даних", "попередньої обробки даних", "відбір ознак", "виділення ознак",
        ),
        "visualization": (
            "data visualization", "візуалізація даних", "matplotlib", "seaborn",
            "business intelligence dashboards", "візуалізації даних", "візуалізувати дані",
            "аналітичні панелі",
        ),
        "computer vision": (
            "computer vision", "комп'ютерний зір", "image recognition", "object detection", "machine vision",
            "image classification", "image segmentation", "object tracking", "object recognition",
            "image matching", "комп'ютерного зору", "машинний зір", "розпізнавання зображень",
            "виявлення об'єктів",
        ),
        "nlp": (
            "natural language processing", "nlp", "обробка природної мови", "text vectorization",
            "lemmatization", "text mining", "text preprocessing", "text classification", "sentiment analysis",
            "topic modeling", "named entity recognition", "word embeddings", "text clustering",
            "обробки природної мови", "векторизація тексту", "аналіз тональності",
        ),
        "forecasting": (
            "time series", "часові ряди", "forecasting", "прогнозування", "arima", "time series modeling",
            "time series analysis", "часових рядів", "прогнозування часових рядів", "sequence prediction",
        ),
    },
    "web-development": {
        "web development": (
            "web development", "web programming", "веб розробка", "веброзробка", "веб програмування",
            "веб застосунки", "веб застосунків", "вебзастосунків", "web applications", "web engineering",
            "web application development", "web application", "веб застосувань", "вебзастосунки",
            "web застосувань", "web технологій", "веб технології", "вебпрограмування",
            "web ui test automation", "веб розробки", "веброзробки",
        ),
        "frontend": (
            "frontend", "front end", "клієнтська розробка", "клієнтської розробки", "client side development",
            "react", "vue", "angular", "reactjs", "vuejs", "angularjs", "клієнтської частини", "фронтенд",
            "frontend framework",
        ),
        "web interface": (
            "html", "css", "dom", "responsive design", "адаптивний дизайн", "responsive web design",
            "responsive layout", "html5", "css3", "адаптивна верстка", "веб інтерфейс",
        ),
        "javascript": (
            "javascript", "typescript", "node js", "nodejs", "async programming js", "js modules",
            "програмування на javascript",
        ),
        "backend": (
            "backend", "back end", "серверна розробка", "django", "flask", "fastapi", "express",
            "spring boot", "asp net", "laravel", "php", "aspnet", "expressjs", "express js", "spring mvc",
            "spring framework", "серверної розробки", "серверна частина", "бекенд", "рнр",
        ),
        "web api": (
            "rest", "restful", "graphql", "web api", "http", "websocket", "rest api", "rest apis",
            "restful api", "websockets", "web server configuration", "веб сервер", "веб сервісів",
        ),
        "web architecture": (
            "web architecture", "microservices", "мікросервіси", "web services", "microservice architecture",
            "web service", "мікросервісна архітектура", "веб сервіси", "веб архітектура",
        ),
    },
    "embedded": {
        "embedded systems": (
            "embedded", "embedded systems", "вбудовані системи", "вбудованих систем", "embedded software",
            "вбудоване програмне забезпечення", "embedded linux", "embedded simulation", "embedded system",
            "embedded development", "вбудованих пристроїв", "вбудовані пристрої",
        ),
        "microcontrollers": (
            "microcontrollers", "microcontroller", "мікроконтролерів", "мікроконтролери", "microprocessor",
            "мікропроцесорні технології", "arm cortex", "stm32", "arduino", "esp32", "arm assembly",
            "microprocessor systems", "мікропроцесорні системи", "мікроконтролера", "мікроконтролерах",
        ),
        "firmware": (
            "firmware", "embedded c", "bare metal", "прошивка", "embedded programming",
            "hardware register manipulation", "cross compilation", "мікропрограма пристрою", "прошивки",
        ),
        "real time": (
            "real time systems", "rtos", "freertos", "системи реального часу", "real time scheduling",
            "real time operating system", "систем реального часу", "ос реального часу",
        ),
        "hardware interfaces": (
            "i2c", "spi", "uart", "gpio", "can bus", "device drivers", "драйвери пристроїв",
            "peripheral configuration", "peripheral interfacing", "device driver", "modbus",
            "hardware interrupt handling", "налаштування периферії", "драйвер пристрою",
        ),
        "iot": (
            "internet of things", "iot", "інтернет речей", "mqtt", "wireless sensor networks",
            "інтернету речей", "інтернетом речей", "industrial iot", "інтернет речей iot",
        ),
        "digital hardware": (
            "fpga", "verilog", "vhdl", "digital electronics", "цифрова схемотехніка",
            "digital circuit synthesis", "digital circuit design", "digital circuit simulation",
            "programmable logic", "alu design", "цифрової схемотехніки", "цифрових схем",
        ),
    },
}

FOUNDATIONS = {
    "data-science": {
        "statistics": (
            "statistics", "probability theory", "статистика", "теорія ймовірностей",
            "probability distributions", "random variables", "conditional probability",
            "probability calculation", "probability computation", "descriptive statistics",
            "теорії ймовірностей", "теорія імовірностей", "описова статистика", "випадкові величини",
        ),
        "linear algebra": (
            "linear algebra", "лінійна алгебра", "лінійної алгебри", "matrix algebra", "matrix operations",
            "vector algebra", "linear systems solving", "numerical linear systems", "linear system solving",
            "eigenvalues eigenvectors", "матрична алгебра", "систем лінійних рівнянь",
        ),
        "statistical inference": (
            "statistical inference", "hypothesis testing", "математична статистика",
            "математичної статистики", "перевірка гіпотез", "statistical estimation",
            "statistical parameter estimation", "interval estimation", "regression analysis",
            "regression modeling", "regression correlation analysis", "regression and correlation analysis",
            "variance analysis", "anova", "регресійний аналіз", "статистичне оцінювання",
            "перевірки статистичних гіпотез",
        ),
        "numerical optimization": (
            "numerical optimization", "gradient descent", "чисельна оптимізація", "градієнтний спуск",
            "gradient hessian", "gradient based optimization", "gradient descent methods",
            "методи градієнтного спуску", "чисельної оптимізації",
        ),
        "data engineering": (
            "data engineering", "data warehousing", "etl", "сховища даних", "data warehouse",
            "data warehouses", "data marts", "olap", "сховищ даних", "сховище даних",
        ),
        "analytical SQL": (
            "sql analytical queries", "sql analytic functions", "sql aggregation", "sql window functions",
            "window functions", "window partitioning", "віконні функції", "аналітичні запити",
        ),
    },
    "web-development": {
        "relational databases": (
            "relational databases", "relational database", "database design", "sql", "реляційні бази даних",
            "проєктування баз даних", "database normalization", "relational model", "реляційних баз даних",
            "проєктування бази даних", "нормалізація баз даних",
        ),
        "network foundations": (
            "computer networks", "компютерні мережі", "application layer protocols", "tcp ip",
            "мережні інформаційні технології", "ip addressing", "ip subnetting", "network protocol analysis",
            "network management systems", "network configuration", "комп'ютерних мереж", "мережеві протоколи",
            "управління мережами",
        ),
    },
    "embedded": {
        "Linux foundations": (
            "linux", "gnu linux", "linux administration", "linux os basics", "linux command line",
            "linux kernel", "linux system programming", "linux cli", "linux installation",
            "linux network configuration", "linux kernel module", "адміністрування linux",
        ),
        "computer architecture": (
            "computer architecture", "processor architecture", "instruction set architecture",
            "архітектура компютерів", "архітектури компютерів", "архітектура процесорів", "microprogramming",
            "computer arithmetic", "instruction set design", "parallel architecture evaluation",
            "архітектура комп'ютера", "архітектури процесора",
        ),
        "electronics foundations": (
            "electronics", "електроніка", "електроніки", "circuit design", "digital logic design",
            "boolean algebra", "цифрова логіка", "комбінаційна логіка", "dc circuit analysis",
            "ac circuit analysis", "analog circuit analysis", "op amp circuit analysis", "електричних кіл",
            "електронних схем",
        ),
        "systems programming": (
            "system programming", "systems programming", "системне програмування", "системного програмування",
            "system calls programming", "inter process communication", "assembly language programming",
            "x86 assembly programming", "системні виклики",
        ),
        "operating systems": (
            "operating systems", "operating system", "operating systems basics", "command line basics",
            "операційні системи", "операційних систем", "операційної системи", "os kernel architecture",
            "virtual memory management", "cpu scheduling", "планування процесів", "операційна система",
        ),
        "C programming": (
            "c programming", "c language", "програмування на c", "програмування мовою c",
            "програмування на с", "програмування мовою с", "c pointers", "c dynamic memory", "c basic syntax",
            "dynamic memory management c", "вказівники в c", "мова с",
        ),
    },
}

SUPPORT = {
    "data-science": {
        "artificial intelligence": (
            "artificial intelligence", "штучний інтелект", "штучного інтелекту", "intelligent agents",
            "інтелектуальні агенти", "probabilistic reasoning",
        ),
        "Python fundamentals": (
            "python programming", "python basics", "python collections", "python fundamentals",
            "основи програмування мовою python", "програмування на python",
        ),
        "multivariate calculus": (
            "multivariable differential calculus", "multivariable differentiation",
            "multivariable optimization", "multivariable extrema", "функцій багатьох змінних",
            "частинні похідні",
        ),
        "statistical signals": (
            "kalman filtering", "kalman filters", "spectral analysis", "statistical data generation",
            "фільтр калмана", "спектральний аналіз",
        ),
        "image preprocessing": (
            "digital image processing", "image filtering", "image preprocessing", "цифрова обробка зображень",
            "фільтрація зображень",
        ),
    },
    "web-development": {
        "software design": (
            "software architecture", "архітектура програмного забезпечення", "software testing",
            "тестування програмного забезпечення", "architectural patterns", "automated software testing",
            "архітектури програмного забезпечення", "тестування пз",
        ),
    },
    "embedded": {
        "signal processing": (
            "digital signal processing", "цифрова обробка сигналів", "цифрової обробки сигналів",
            "digital filters", "цифрові фільтри", "fir filter design", "iir filter design",
            "сигнальний процесор", "цифрових фільтрів",
        ),
        "industrial robotics": (
            "industrial robots", "промислових роботів", "robot control", "robot sensors", "robotic sensors",
            "robotic information systems", "robot trajectory programming", "системи роботів",
            "сенсорні системи роботів",
        ),
    },
}
