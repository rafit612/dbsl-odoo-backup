/** @odoo-module **/

import { registry } from "@web/core/registry";
import { CharField } from "@web/views/fields/char/char_field";
import { useService } from "@web/core/utils/hooks";

export class CityAutocompleteBangladesh extends CharField {
    static template = "web.CharField";

    setup() {
        super.setup();
        this.rpc = useService("rpc");
        this.bangadeshCities = {};
        this.loadBangladeshCities();
    }

    async loadBangladeshCities() {
        try {
            this.bangadeshCities = await this.rpc("/web/dataset/call_kw", {
                model: "res.partner",
                method: "get_bangladesh_cities_by_division",
                args: [],
                kwargs: {}
            });
        } catch (error) {
            console.error("Failed to load Bangladesh cities:", error);
            // Fallback data
            this.bangadeshCities = {
                'Dhaka': ['Dhaka', 'Gazipur', 'Narayanganj', 'Savar', 'Tangail', 'Manikganj'],
                'Chittagong': ['Chittagong', 'Cox\'s Bazar', 'Comilla', 'Feni', 'Brahmanbaria'],
                'Rajshahi': ['Rajshahi', 'Bogura', 'Pabna', 'Sirajganj', 'Natore'],
                'Khulna': ['Khulna', 'Jessore', 'Narail', 'Magura', 'Jhenaidah'],
                'Sylhet': ['Sylhet', 'Moulvibazar', 'Habiganj', 'Sunamganj'],
                'Barisal': ['Barisal', 'Patuakhali', 'Bhola', 'Pirojpur'],
                'Rangpur': ['Rangpur', 'Dinajpur', 'Gaibandha', 'Kurigram'],
                'Mymensingh': ['Mymensingh', 'Jamalpur', 'Netrakona', 'Sherpur']
            };
        }
    }

    getCitiesForDivision(divisionName) {
        return this.bangadeshCities[divisionName] || [];
    }

    getCurrentDivision() {
        // Get the state_id field value from the form
        const stateField = this.props.record.data.state_id;
        if (stateField && stateField[1]) {
            return stateField[1]; // The display name of the state/division
        }
        return null;
    }

    getSuggestions(inputValue) {
        const currentDivision = this.getCurrentDivision();
        let allCities = [];

        if (currentDivision) {
            // Get cities for the selected division
            allCities = this.getCitiesForDivision(currentDivision);
        } else {
            // If no division selected, show all cities
            allCities = Object.values(this.bangadeshCities).flat();
        }

        // Filter cities based on input
        const filteredCities = allCities.filter(city =>
            city.toLowerCase().includes(inputValue.toLowerCase())
        );

        // Sort by relevance (exact match first, then starts with, then contains)
        return filteredCities.sort((a, b) => {
            const aLower = a.toLowerCase();
            const bLower = b.toLowerCase();
            const inputLower = inputValue.toLowerCase();

            if (aLower === inputLower) return -1;
            if (bLower === inputLower) return 1;
            if (aLower.startsWith(inputLower) && !bLower.startsWith(inputLower)) return -1;
            if (bLower.startsWith(inputLower) && !aLower.startsWith(inputLower)) return 1;
            return a.localeCompare(b);
        });
    }

    onInput(ev) {
        super.onInput(ev);
        this.showSuggestions(ev.target.value);
    }

    showSuggestions(inputValue) {
        this.hideSuggestions();

        if (!inputValue || inputValue.length < 2) {
            return;
        }

        const suggestions = this.getSuggestions(inputValue);
        if (suggestions.length === 0) {
            return;
        }

        // Create suggestions dropdown
        const suggestionsList = document.createElement('ul');
        suggestionsList.className = 'o_city_suggestions list-group position-absolute w-100';
        suggestionsList.style.cssText = `
            z-index: 1050;
            max-height: 200px;
            overflow-y: auto;
            background: white;
            border: 1px solid #ced4da;
            border-radius: 0.25rem;
            box-shadow: 0 0.125rem 0.25rem rgba(0, 0, 0, 0.075);
        `;

        suggestions.slice(0, 10).forEach(city => {
            const li = document.createElement('li');
            li.className = 'list-group-item list-group-item-action cursor-pointer';
            li.textContent = city;
            li.style.cssText = 'padding: 0.5rem 0.75rem; border: none; border-bottom: 1px solid #dee2e6;';

            li.addEventListener('mouseenter', () => {
                li.style.backgroundColor = '#f8f9fa';
            });
            li.addEventListener('mouseleave', () => {
                li.style.backgroundColor = 'white';
            });
            li.addEventListener('click', () => {
                this.selectCity(city);
            });

            suggestionsList.appendChild(li);
        });

        // Position the suggestions
        const inputElement = this.input;
        const inputRect = inputElement.getBoundingClientRect();
        const inputParent = inputElement.parentElement;

        inputParent.style.position = 'relative';
        inputParent.appendChild(suggestionsList);

        // Add click outside listener to hide suggestions
        this.outsideClickHandler = (ev) => {
            if (!suggestionsList.contains(ev.target) && ev.target !== inputElement) {
                this.hideSuggestions();
            }
        };
        document.addEventListener('click', this.outsideClickHandler);
    }

    selectCity(cityName) {
        this.input.value = cityName;
        this.input.dispatchEvent(new Event('input', { bubbles: true }));
        this.input.dispatchEvent(new Event('change', { bubbles: true }));
        this.hideSuggestions();
    }

    hideSuggestions() {
        const existingSuggestions = document.querySelector('.o_city_suggestions');
        if (existingSuggestions) {
            existingSuggestions.remove();
        }
        if (this.outsideClickHandler) {
            document.removeEventListener('click', this.outsideClickHandler);
            this.outsideClickHandler = null;
        }
    }

    onFocusout(ev) {
        // Delay hiding suggestions to allow for click selection
        setTimeout(() => {
            if (!document.querySelector('.o_city_suggestions:hover')) {
                this.hideSuggestions();
            }
        }, 150);
        super.onFocusout(ev);
    }

    willUnmount() {
        this.hideSuggestions();
        super.willUnmount();
    }
}

// Register the widget
registry.category("fields").add("city_autocomplete_bangladesh", {
    component: CityAutocompleteBangladesh,
});