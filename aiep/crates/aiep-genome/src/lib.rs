//! Versioned capability definitions for AIEP v0.1.
//!
//! The genome records what a component is allowed to claim it can do. It never
//! grants runtime permissions and never treats a declaration as proof.

use aiep_core::{AiepError, AiepResult, CapabilityId, EvidenceId};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{HashMap, HashSet};

/// Minimal JSON Schema subset sufficient for v0.1 capability contracts.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct JsonSchema {
    pub schema: Value,
}

impl JsonSchema {
    pub fn new(schema: Value) -> AiepResult<Self> {
        let parsed = Self { schema };
        parsed.validate_definition()?;
        Ok(parsed)
    }

    pub fn validate_definition(&self) -> AiepResult<()> {
        if !self.schema.is_object() && !self.schema.is_boolean() {
            return Err(AiepError::Schema(
                "schema definition must be a JSON object or boolean".into(),
            ));
        }
        Ok(())
    }

    pub fn validate(&self, value: &Value) -> AiepResult<()> {
        validate_value(&self.schema, value, "$")
    }
}

fn type_matches(expected: &str, value: &Value) -> bool {
    match expected {
        "object" => value.is_object(),
        "array" => value.is_array(),
        "string" => value.is_string(),
        "number" => value.is_number(),
        "integer" => value
            .as_f64()
            .map(|n| n.fract() == 0.0 && value.is_number())
            .unwrap_or(false),
        "boolean" => value.is_boolean(),
        "null" => value.is_null(),
        _ => false,
    }
}

fn validate_value(schema: &Value, value: &Value, path: &str) -> AiepResult<()> {
    if schema == &Value::Bool(true) {
        return Ok(());
    }
    if schema == &Value::Bool(false) {
        return Err(AiepError::Schema(format!(
            "{path}: schema rejects all values"
        )));
    }
    let Some(object) = schema.as_object() else {
        return Err(AiepError::Schema(format!(
            "{path}: schema must be an object"
        )));
    };

    if let Some(schema_type) = object.get("type") {
        let matches = if let Some(kind) = schema_type.as_str() {
            type_matches(kind, value)
        } else if let Some(kinds) = schema_type.as_array() {
            kinds
                .iter()
                .filter_map(Value::as_str)
                .any(|kind| type_matches(kind, value))
        } else {
            return Err(AiepError::Schema(format!(
                "{path}: 'type' must be a string or array of strings"
            )));
        };
        if !matches {
            return Err(AiepError::Schema(format!(
                "{path}: value does not match expected type {schema_type}"
            )));
        }
    }

    if let Some(allowed) = object.get("enum").and_then(Value::as_array) {
        if !allowed.iter().any(|candidate| candidate == value) {
            return Err(AiepError::Schema(format!(
                "{path}: value is not one of the allowed enum values"
            )));
        }
    }

    if let (Some(minimum), Some(number)) = (object.get("minimum"), value.as_f64()) {
        if let Some(bound) = minimum.as_f64() {
            if number < bound {
                return Err(AiepError::Schema(format!(
                    "{path}: value {number} is below minimum {bound}"
                )));
            }
        }
    }
    if let (Some(maximum), Some(number)) = (object.get("maximum"), value.as_f64()) {
        if let Some(bound) = maximum.as_f64() {
            if number > bound {
                return Err(AiepError::Schema(format!(
                    "{path}: value {number} is above maximum {bound}"
                )));
            }
        }
    }

    if let Some(text) = value.as_str() {
        let length = text.chars().count();
        if let Some(min_length) = object.get("minLength").and_then(Value::as_u64) {
            if (length as u64) < min_length {
                return Err(AiepError::Schema(format!(
                    "{path}: string length {length} is below minLength {min_length}"
                )));
            }
        }
        if let Some(max_length) = object.get("maxLength").and_then(Value::as_u64) {
            if (length as u64) > max_length {
                return Err(AiepError::Schema(format!(
                    "{path}: string length {length} exceeds maxLength {max_length}"
                )));
            }
        }
    }

    if let Some(items) = value.as_array() {
        if let Some(min_items) = object.get("minItems").and_then(Value::as_u64) {
            if (items.len() as u64) < min_items {
                return Err(AiepError::Schema(format!(
                    "{path}: array has {} items, below minItems {min_items}",
                    items.len()
                )));
            }
        }
        if let Some(max_items) = object.get("maxItems").and_then(Value::as_u64) {
            if (items.len() as u64) > max_items {
                return Err(AiepError::Schema(format!(
                    "{path}: array has {} items, exceeds maxItems {max_items}",
                    items.len()
                )));
            }
        }
        if let Some(item_schema) = object.get("items") {
            for (index, item) in items.iter().enumerate() {
                validate_value(item_schema, item, &format!("{path}[{index}]"))?;
            }
        }
    }

    if let Some(map) = value.as_object() {
        if let Some(required) = object.get("required").and_then(Value::as_array) {
            for key in required.iter().filter_map(Value::as_str) {
                if !map.contains_key(key) {
                    return Err(AiepError::Schema(format!(
                        "{path}: missing required property '{key}'"
                    )));
                }
            }
        }
        let properties = object.get("properties").and_then(Value::as_object);
        let deny_additional = object
            .get("additionalProperties")
            .and_then(Value::as_bool)
            .map(|allowed| !allowed)
            .unwrap_or(false);
        if deny_additional {
            for key in map.keys() {
                let declared = properties
                    .map(|props| props.contains_key(key))
                    .unwrap_or(false);
                if !declared {
                    return Err(AiepError::Schema(format!(
                        "{path}: additional property '{key}' is not allowed"
                    )));
                }
            }
        }
        if let Some(props) = properties {
            for (key, property_schema) in props {
                if let Some(property_value) = map.get(key) {
                    validate_value(property_schema, property_value, &format!("{path}.{key}"))?;
                }
            }
        }
    }

    Ok(())
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum VerificationMechanism {
    SchemaValidation,
    Compilation,
    UnitTests,
    IntegrationTests,
    PropertyTests,
    BaselineComparison,
    ArtifactIntegrity,
    SecurityPolicy,
    Reproducibility,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct VerificationPolicy {
    #[serde(default)]
    pub mechanisms: Vec<VerificationMechanism>,
    #[serde(default = "default_true")]
    pub require_independent_verifier: bool,
}

fn default_true() -> bool {
    true
}

impl Default for VerificationPolicy {
    fn default() -> Self {
        Self {
            mechanisms: vec![
                VerificationMechanism::SchemaValidation,
                VerificationMechanism::ArtifactIntegrity,
            ],
            require_independent_verifier: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Default)]
pub struct CapabilityProvenance {
    #[serde(default)]
    pub source: String,
    #[serde(default)]
    pub evidence_id: Option<EvidenceId>,
    #[serde(default)]
    pub verified: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Capability {
    pub id: CapabilityId,
    pub name: String,
    pub description: String,
    pub input_schema: JsonSchema,
    pub output_schema: JsonSchema,
    #[serde(default)]
    pub requirements: Vec<CapabilityId>,
    pub version: String,
    #[serde(default)]
    pub verification_policy: VerificationPolicy,
    #[serde(default)]
    pub provenance: CapabilityProvenance,
}

impl Capability {
    pub fn validate(&self) -> AiepResult<()> {
        if self.name.trim().is_empty() {
            return Err(AiepError::Validation(
                "capability name must not be empty".into(),
            ));
        }
        if self.version.trim().is_empty() {
            return Err(AiepError::Validation(
                "capability version must not be empty".into(),
            ));
        }
        if self.requirements.contains(&self.id) {
            return Err(AiepError::Validation(
                "capability cannot require itself".into(),
            ));
        }
        self.input_schema.validate_definition()?;
        self.output_schema.validate_definition()?;
        Ok(())
    }
}

#[derive(Debug, Default)]
pub struct CapabilityGenome {
    entries: HashMap<(CapabilityId, String), Capability>,
    latest: HashMap<CapabilityId, String>,
}

impl CapabilityGenome {
    pub fn new() -> Self {
        Self::default()
    }

    /// Register an immutable capability version.
    ///
    /// Re-registering an identical version is idempotent. Mutating a released
    /// version is rejected.
    pub fn register(&mut self, capability: Capability) -> AiepResult<()> {
        capability.validate()?;
        let key = (capability.id, capability.version.clone());
        if let Some(existing) = self.entries.get(&key) {
            if existing == &capability {
                return Ok(());
            }
            return Err(AiepError::Validation(format!(
                "capability {} version {} is already released and immutable",
                capability.id, capability.version
            )));
        }
        let id = capability.id;
        let version = capability.version.clone();
        self.entries.insert(key, capability);
        self.latest.insert(id, version);
        Ok(())
    }

    pub fn get(&self, id: CapabilityId, version: &str) -> Option<&Capability> {
        self.entries.get(&(id, version.to_string()))
    }

    pub fn latest(&self, id: CapabilityId) -> Option<&Capability> {
        let version = self.latest.get(&id)?;
        self.get(id, version)
    }

    pub fn contains(&self, id: CapabilityId) -> bool {
        self.latest.contains_key(&id)
    }

    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Look up a definition for a capability claim. This only proves that the
    /// definition exists; it never proves that an agent actually possesses it.
    pub fn require_definition(&self, id: CapabilityId) -> AiepResult<&Capability> {
        self.latest(id)
            .ok_or_else(|| AiepError::NotFound(format!("capability {id} is not defined")))
    }

    pub fn validate_input(
        &self,
        id: CapabilityId,
        version: Option<&str>,
        input: &Value,
    ) -> AiepResult<()> {
        let capability = self.resolve(id, version)?;
        capability.input_schema.validate(input)
    }

    pub fn validate_output(
        &self,
        id: CapabilityId,
        version: Option<&str>,
        output: &Value,
    ) -> AiepResult<()> {
        let capability = self.resolve(id, version)?;
        capability.output_schema.validate(output)
    }

    fn resolve(&self, id: CapabilityId, version: Option<&str>) -> AiepResult<&Capability> {
        match version {
            Some(version) => self.get(id, version).ok_or_else(|| {
                AiepError::NotFound(format!("capability {id} version {version} is not defined"))
            }),
            None => self
                .latest(id)
                .ok_or_else(|| AiepError::NotFound(format!("capability {id} is not defined"))),
        }
    }

    /// Resolve transitive requirements. Cycles and missing requirements fail.
    /// Returned order is dependencies first.
    pub fn resolve_requirements(
        &self,
        id: CapabilityId,
        version: Option<&str>,
    ) -> AiepResult<Vec<CapabilityId>> {
        let root = self.resolve(id, version)?;
        let mut visiting = HashSet::new();
        let mut visited = HashSet::new();
        let mut ordered = Vec::new();
        self.visit_requirements(root, &mut visiting, &mut visited, &mut ordered)?;
        Ok(ordered)
    }

    fn visit_requirements(
        &self,
        capability: &Capability,
        visiting: &mut HashSet<CapabilityId>,
        visited: &mut HashSet<CapabilityId>,
        ordered: &mut Vec<CapabilityId>,
    ) -> AiepResult<()> {
        if visited.contains(&capability.id) {
            return Ok(());
        }
        if !visiting.insert(capability.id) {
            return Err(AiepError::Validation(format!(
                "capability dependency cycle involving {}",
                capability.id
            )));
        }
        for requirement in &capability.requirements {
            let dependency = self.latest(*requirement).ok_or_else(|| {
                AiepError::Validation(format!(
                    "capability {} requires missing capability {}",
                    capability.id, requirement
                ))
            })?;
            self.visit_requirements(dependency, visiting, visited, ordered)?;
        }
        visiting.remove(&capability.id);
        visited.insert(capability.id);
        ordered.push(capability.id);
        Ok(())
    }

    pub fn compatibility_check(&self, id: CapabilityId, version: Option<&str>) -> AiepResult<()> {
        self.resolve(id, version)?;
        self.resolve_requirements(id, version)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aiep_core::new_id;
    use serde_json::json;

    fn schema() -> JsonSchema {
        JsonSchema::new(json!({
            "type": "object",
            "required": ["value"],
            "properties": {
                "value": {"type": "integer", "minimum": 0}
            },
            "additionalProperties": false
        }))
        .unwrap()
    }

    fn capability(name: &str, version: &str) -> Capability {
        Capability {
            id: new_id(),
            name: name.into(),
            description: "test capability".into(),
            input_schema: schema(),
            output_schema: schema(),
            requirements: Vec::new(),
            version: version.into(),
            verification_policy: VerificationPolicy::default(),
            provenance: CapabilityProvenance {
                source: "test-suite".into(),
                evidence_id: None,
                verified: false,
            },
        }
    }

    #[test]
    fn schema_subset_validates_ground_truth_shapes() {
        let schema = schema();
        assert!(schema.validate(&json!({"value": 3})).is_ok());
        assert!(schema.validate(&json!({})).is_err());
        assert!(schema.validate(&json!({"value": -1})).is_err());
        assert!(schema
            .validate(&json!({"value": 3, "extra": true}))
            .is_err());
        assert!(schema.validate(&json!({"value": "3"})).is_err());

        let text = JsonSchema::new(json!({"type": "string", "minLength": 2, "enum": ["ok", "no"]}))
            .unwrap();
        assert!(text.validate(&json!("ok")).is_ok());
        assert!(text.validate(&json!("maybe")).is_err());
        assert!(JsonSchema::new(json!([])).is_err());
    }

    #[test]
    fn released_versions_are_immutable() {
        let mut genome = CapabilityGenome::new();
        let cap = capability("parse", "1.0.0");
        genome.register(cap.clone()).unwrap();
        genome.register(cap.clone()).unwrap();

        let mut mutated = cap.clone();
        mutated.description = "changed after release".into();
        let error = genome.register(mutated).unwrap_err();
        assert!(matches!(error, AiepError::Validation(_)));
    }

    #[test]
    fn requirements_resolve_and_cycles_are_rejected() {
        let mut genome = CapabilityGenome::new();
        let base = capability("base", "1.0.0");
        let mut middle = capability("middle", "1.0.0");
        middle.requirements.push(base.id);
        let mut top = capability("top", "1.0.0");
        top.requirements.push(middle.id);

        genome.register(base.clone()).unwrap();
        genome.register(middle.clone()).unwrap();
        genome.register(top.clone()).unwrap();

        assert_eq!(
            genome.resolve_requirements(top.id, Some("1.0.0")).unwrap(),
            vec![base.id, middle.id, top.id]
        );

        let mut first = capability("cycle-a", "1.0.0");
        let mut second = capability("cycle-b", "1.0.0");
        first.requirements.push(second.id);
        second.requirements.push(first.id);
        genome.register(first).unwrap();
        genome.register(second).unwrap();
        assert!(genome
            .resolve_requirements(capability("x", "1.0.0").id, None)
            .is_err());

        let mut orphan = capability("orphan", "1.0.0");
        orphan.requirements.push(new_id());
        genome.register(orphan.clone()).unwrap();
        let error = genome.resolve_requirements(orphan.id, None).unwrap_err();
        assert!(matches!(error, AiepError::Validation(_)));
    }

    #[test]
    fn schema_validation_and_provenance_are_honest() {
        let mut genome = CapabilityGenome::new();
        let cap = capability("inspect", "1.0.0");
        genome.register(cap.clone()).unwrap();
        assert!(genome
            .validate_input(cap.id, None, &json!({"value": 5}))
            .is_ok());
        assert!(genome
            .validate_input(cap.id, None, &json!({"value": -5}))
            .is_err());
        assert!(genome
            .validate_output(cap.id, None, &json!({"value": 5}))
            .is_ok());

        let latest = genome.latest(cap.id).unwrap();
        assert_eq!(latest.provenance.source, "test-suite");
        assert!(!latest.provenance.verified);
        assert!(
            genome
                .require_definition(cap.id)
                .unwrap()
                .verification_policy
                .require_independent_verifier
        );
    }
}
