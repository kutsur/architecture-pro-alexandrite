# Задание 3.1. Трейсинг с OpenTelemetry и Jaeger (MVP в Kubernetes)

MVP из двух сервисов в Kubernetes (Minikube) с распределённой трассировкой
через OpenTelemetry и Jaeger.

## Что внутри

- **service-a (order-service)** - принимает HTTP-запрос и вызывает service-b.
  - `GET /` - демо-заказ, вызывает service-b (используется для проверки `wget http://service-a:8080`);
  - `GET /orders/{order_id}/price` - стоимость конкретного заказа.
- **service-b (pricing-service)** - считает стоимость по сложности 3D-модели.
  - `GET /calculate?order_id=...&complexity=...`.

Контекст трассировки прокидывается автоматически: `RequestsInstrumentor` в
service-a добавляет trace-заголовки в исходящий запрос, а `FastAPIInstrumentor`
в service-b извлекает их. Поэтому вызов `service-a -> service-b` целиком
попадает в **один трейс**.

## Требования
- Minikube
- kubectl
- Docker

## Установка

### 1. Запуск Minikube
```bash
minikube start --addons=ingress
```

### 2. Установка cert-manager
```bash
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.3/cert-manager.yaml
```

### 3. Развёртывание Jaeger
```bash
kubectl create namespace observability
kubectl create -f https://github.com/jaegertracing/jaeger-operator/releases/download/v1.51.0/jaeger-operator.yaml -n observability
kubectl apply -f k8s/jaeger-instance.yaml
```

### 4. Сборка и деплой сервисов
```bash
# Сборка образов в docker-демоне Minikube
minikube image build -t service-a:latest services/service-a/
minikube image build -t service-b:latest services/service-b/

# Развёртывание
kubectl apply -f k8s/services.yaml
```

## Проверка работы

### Вызов сервисов
```bash
# Вызов service-a, который вызывает service-b
kubectl exec -it $(kubectl get pods -l app=service-a -o jsonpath='{.items[0].metadata.name}') -- wget -qO- http://service-a:8080

# Либо конкретный заказ
kubectl exec -it $(kubectl get pods -l app=service-a -o jsonpath='{.items[0].metadata.name}') -- \
  wget -qO- "http://service-a:8080/orders/123/price"
```

### Открыть Jaeger UI
```bash
kubectl port-forward svc/simplest-query 16686:16686
```
Открыть в браузере: http://localhost:16686

В Jaeger UI выбрать Service = `order-service`, нажать **Find Traces** и открыть
трейс. В нём видна цепочка спанов через оба сервиса в одном трейсе:
`order-service: GET /orders/{order_id}/price` -> `get_order_price` -> `GET /calculate http send` -> `pricing-service: GET /calculate` -> `calculate_price`.

Скриншоты результата (`../screenshots/`):
- `jaeger_trace.png` - детальный вид трейса (Services: 2, Total Spans: 9), спаны order-service и pricing-service в одном дереве;
- `jaeger_search.png` - список трейсов, в каждом `order-service (5) + pricing-service (4)`.

> Примечание. В образ добавлен пакет `setuptools` (requirements.txt): в Python 3.13
> модуль `pkg_resources` больше не входит в стандартную поставку, а его требует
> `opentelemetry-instrumentation`. Без него контейнеры падают с `ModuleNotFoundError`.

## Структура проекта
- `services/service-a/` - исходный код service-a (order-service)
- `services/service-b/` - исходный код service-b (pricing-service)
- `k8s/services.yaml` - манифесты Deployment/Service для обоих сервисов
- `k8s/jaeger-instance.yaml` - манифест Jaeger (all-in-one, in-memory)
