//! PyO3 binding for the pinned UnitsML Rust runtime.
use pyo3::create_exception;
use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyBytes, PyString};
use std::panic::{catch_unwind, AssertUnwindSafe};
use unitsml_rs::evaluate_json;

create_exception!(unitsml_py, UnitsMLNativeError, pyo3::exceptions::PyException);

fn reply(bytes: &[u8]) -> PyResult<String> {
    match catch_unwind(AssertUnwindSafe(|| evaluate_json(bytes))) {
        Ok(value) => Ok(value.to_string()),
        Err(_) => Err(UnitsMLNativeError::new_err(
            "native UnitsML runtime panicked",
        )),
    }
}

#[pyfunction]
fn abi_version() -> u32 {
    1
}

#[pyfunction]
fn evaluate_wire_json(request: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(text) = request.cast::<PyString>() {
        let request_text = text.to_cow()?;
        return reply(request_text.as_bytes());
    }
    if let Ok(bytes) = request.cast::<PyBytes>() {
        return reply(bytes.as_bytes());
    }
    Err(PyTypeError::new_err(
        "UnitsML wire request must be str or bytes",
    ))
}

#[pymodule]
fn unitsml_py(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add(
        "UnitsMLNativeError",
        module.py().get_type::<UnitsMLNativeError>(),
    )?;
    module.add_function(wrap_pyfunction!(abi_version, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_wire_json, module)?)?;
    Ok(())
}
