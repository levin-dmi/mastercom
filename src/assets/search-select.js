/** Поиск по реквизитам вариантов, разрешённых Django-формой. */
document.addEventListener("DOMContentLoaded", () => {
    if (typeof TomSelect === "undefined") return;

    for (const select of document.querySelectorAll("select[data-searchable]")) {
        new TomSelect(select, {
            allowEmptyOption: !select.required,
            maxOptions: null,
            placeholder: "Введите номер, код или название",
            searchField: ["code", "name"],
            score(query) {
                const needle = query.trim().toLowerCase();
                const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
                const wordStart = new RegExp(`(?:^|[^\\p{L}\\p{N}])${escaped}`, "u");
                return (option) => {
                    const values = [option.code, option.name].filter(Boolean)
                        .map((value) => value.toLowerCase());
                    if (values.includes(needle)) return 3;
                    if (values.some((value) => wordStart.test(value))) return 2;
                    return values.some((value) => value.includes(needle)) ? 1 : 0;
                };
            },
            render: {
                no_results: () => '<div class="no-results">Совпадений нет</div>',
            },
        });
    }
});
