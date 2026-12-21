# Invoice workflow diagram

```mermaid
sequenceDiagram
    actor Agent
    participant UI as React UI
    participant API as FastAPI
    participant PDF as PDF extractor
    participant XLS as ALB Excel service
    participant DB as MySQL
    participant SOP as Validator
    participant COR as Corrigo adapter

    Agent->>UI: Upload PDF / enter PO
    UI->>API: POST /api/upload-pdf or GET /api/lookup
    API->>DB: Archive uploaded document bytes
    API->>PDF: Extract fields, line items, confidence, bounding boxes
    PDF-->>API: Extracted invoice
    API->>XLS: Match PO to tracker row
    XLS-->>API: ALB record (if found)
    API-->>UI: Invoice data + lookup result
    Agent->>UI: Review/edit fields and confirmations
    UI->>API: POST /api/invoices/autosave
    API->>DB: Save draft
    UI->>API: POST /api/validate
    API->>SOP: Check rules and prepare payload
    SOP-->>API: Blocks, warnings, totals, payload
    API-->>UI: Show validation results
    Agent->>UI: Submit
    UI->>API: POST /api/submit
    API->>SOP: Validate again
    alt Block or unresolved warning
        SOP-->>API: Cannot submit normally
    else Eligible / special portal state
        API->>COR: Model outcome; retry target uploads up to 3 times
        COR-->>API: Simulated statuses and link
    end
    API->>DB: Save invoice state and status
    API->>XLS: Write status and audit fields
    API-->>UI: Final result
    UI-->>Agent: Show result and any review action
```

The diagram is a logical flow, not a claim that the Corrigo website is automated. The current transfer adapter simulates outcomes.

If the PO was opened before, one `Duplicate` badge is shown beside PO search. It does not block opening the invoice, and the invoice details panel itself does not display a duplicate label. If multiple uploaded PDFs match a PO, the newest is opened first and only that PDF's saved draft is restored.
