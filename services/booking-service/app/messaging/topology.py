EXCHANGE_BOOKING = "booking.events"
EXCHANGE_PAYMENT = "payment.events"
EXCHANGE_CATALOG = "catalog.events"

RK_BOOKING_CREATED = "booking.booking.created.v1"
RK_BOOKING_CONFIRMED = "booking.booking.confirmed.v1"
RK_BOOKING_CANCELLED = "booking.booking.cancelled.v1"
RK_BOOKING_EXPIRED = "booking.booking.expired.v1"

RK_PAYMENT_SUCCEEDED = "payment.payment.succeeded.v1"
RK_PAYMENT_FAILED = "payment.payment.failed.v1"

RK_CATALOG_PUBLISHED = "catalog.event.published.v1"
RK_CATALOG_CANCELLED = "catalog.event.cancelled.v1"

QUEUE_PAYMENT_RESULTS = "booking.payment-results"
QUEUE_PAYMENT_RESULTS_RETRY = "booking.payment-results.retry"
QUEUE_PAYMENT_RESULTS_DLQ = "booking.payment-results.dlq"
QUEUE_CATALOG_EVENTS = "booking.catalog-events"
QUEUE_CATALOG_EVENTS_DLQ = "booking.catalog-events.dlq"

PAYMENT_RESULT_KEYS = [RK_PAYMENT_SUCCEEDED, RK_PAYMENT_FAILED]
CATALOG_EVENT_KEYS = [RK_CATALOG_PUBLISHED, RK_CATALOG_CANCELLED]