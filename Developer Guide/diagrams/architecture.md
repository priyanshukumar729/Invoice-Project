# Architecture diagram

This diagram shows the app's runtime parts and where data is stored.

```mermaid
flowchart TB
    subgraph Client[Client]
        Agent[Agent]
        React[React interface]
        Agent --> React
    end
    subgraph Server[Python service]
        Waitress[app.py<br/>Waitress]
        FastAPI[FastAPI<br/>main.py]
        Extractor[PDF extractor]
        Rules[SOP validator]
        Workbook[Excel service]
        Adapter[Corrigo adapter<br/>simulated]
        Waitress --> FastAPI
        FastAPI --> Extractor
        FastAPI --> Rules
        FastAPI --> Workbook
        FastAPI --> Adapter
    end
    subgraph Storage[Persistence]
        MySQL[(MySQL)]
        Uploads[(Local upload archive)]
        ALB[(ALB tracker workbook)]
    end
    React <-->|JSON and images| Waitress
    FastAPI <--> MySQL
    FastAPI <--> Uploads
    Workbook <--> ALB
    Adapter -. outcome is modeled locally .-> FastAPI
```

## Read the diagram

- The browser talks to one Python process. In production, `app.py` serves the built React files and API; during frontend development Vite runs separately and proxies API requests.
- MySQL stores document bytes and invoice history. Local upload files and the ALB workbook remain on disk.
- The Corrigo adapter returns a modeled result; no live Corrigo portal connection is shown because the current code has none.
