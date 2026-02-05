
export const Document_Fields = {
    "soc": {
        "security_classification": "str",
        "issuing_hq": "str",
        "case_title": "str",
        "date_of_case": "date",

        "requires_ifa": "bool",

        "introduction": "str",
        "additional_intro_note": "Optional[str]",

        "items_or_specifications": "List[str]",
        "proposal": "str",
        "proposal_overview": "str",

        "justification": "str",

        "risk_of_non_procurement": "Optional[str]",
        "expected_benefits": "Optional[str]",

        "financials": {
            "quantity": "float",
            "unit_cost_estimate": "float",
            "market_survey_or_quote": "str",
            "code_head": "str",
            "financial_powers": "str",
            "other_financial_notes": "Optional[str]"
        },

        "summary_hint": "Optional[str]",
        "extra_prompt_to_ai": "Optional[str]"
    },
    "service-letter": {
        "security_classification": "str",
        "file_reference": "str",
        "issuing_hq": "str",
        "date_of_letter": "date",
        "addressee_block": "str",
        "subject_title": "str",
        "personal_application": "bool",
        "para1_intro_hint": "str",
        "subpara_1_1_hint": "str",
        "subpara_1_2_list_items": "List[str]",
        "para2_conclusion_hint": "str",
        "sign_rank": "str",
        "sign_appointment": "str",
        "sign_for_whom": "str",
        "ic_number": "Optional[int]",
        "annexures": "Optional[str]",
        "enclosures": "Optional[str]",
        "copy_to_blocks": "List[str]",
        "extra_prompt_to_ai": "Optional[str]"
    }
}


export const templates = [
    {
        id: 'soc',
        name: 'SoC',
        description: 'Generate compliance statements for regulatory requirements',
    },
    {
        id: 'service-letter',
        name: 'Service Letter',
        description: 'Create professional problem statement',
    },
]


export const requiredFields = {
    "soc": ["security_classification",
        "issuing_hq",
        "case_title",
        "date_of_case",
        "requires_ifa",
        "introduction",
        "items_or_specifications",
        "proposal",
        "proposal_overview",
        "justification",
        "financials.quantity",
        "financials.unit_cost_estimate",
        "financials.market_survey_or_quote",
        "financials.code_head",
        "financials.financial_powers"

    ],
    "service-letter": [
        "security_classification",
        "file_reference",
        "issuing_hq",
        "date_of_letter",
        "addressee_block",
        "subject_title",
        "personal_application",
        "para1_intro_hint",
        "subpara_1_1_hint",
        "subpara_1_2_list_items",
        "para2_conclusion_hint",
        "sign_rank",
        "sign_appointment",
        "sign_for_whom",
        "copy_to_blocks"]
}

// for testing session storage
// formData {"soc":{"security_classification":"","issuing_hq":"","case_title":"","date_of_case":"","requires_ifa":false,"introduction":"","additional_intro_note":"","items_or_specifications":[],"proposal":"","proposal_overview":"","justification":"","risk_of_non_procurement":"","expected_benefits":"","financials":{"quantity":"","unit_cost_estimate":"","market_survey_or_quote":"","code_head":"","financial_powers":"","other_financial_notes":""},"summary_hint":"","extra_prompt_to_ai":""},"service-letter":{"security_classification":"CONFIDENTIAL","file_reference":"HQ/OPS/2025/034","issuing_hq":"Headquarters Eastern Command","date_of_letter":"2025-06-28","addressee_block":"The Commanding Officer\\n1st Battalion, The Guards Regiment\\nEastern Sector","subject_title":"Request for Additional Logistics Support","personal_application":true,"para1_intro_hint":"This letter pertains to the requirement for additional logistical support for ongoing operations in the eastern sector.","subpara_1_1_hint":"The following items are urgently required for uninterrupted operational efficiency:","subpara_1_2_list_items":["100 units of field rations","50 sets of winter uniforms","20,000 liters of diesel fuel","10 satellite communication kits"],"para2_conclusion_hint":"You are requested to ensure the dispatch of the above-mentioned items at the earliest for operational readiness.","sign_rank":"Brigadier","sign_appointment":"Commander, Eastern Sector","sign_for_whom":"For General Officer Commanding-in-Chief","ic_number":"234567","annexures":"Annexure A: List of Logistics Items","enclosures":"Enclosure 1: Operational Area Map","copy_to_blocks":["Quartermaster General's Branch","Logistics Division, Eastern Command","Operations Directorate, Army HQ"],"extra_prompt_to_ai":"Draft in formal military communication style"}}