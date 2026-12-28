# Requirement traceability

Requirements are `sphinx-needs` objects written inside the code's docstrings (`.. req::`) and
linked to the tests that verify them (`.. test:: … :links:`). A link to a requirement that does
not exist fails the doc build; a requirement without a test builds and shows an empty
"incoming" column. {doc}`building-the-docs` has the details.

Protocol sequence diagrams ({doc}`protocol-sequences`) are `spec` objects that link to the
requirement each one depicts, so the table below shows the diagram → requirement → test chain.

```{needtable}
:types: req, spec, test
:columns: id, title, status, outgoing, incoming
:style: table
```
