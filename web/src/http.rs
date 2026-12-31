//! The game sites, asked with the browser.
use std::io::Cursor;

use js_sys::{ArrayBuffer, Uint8Array};
use review_core::sites::{Http, HttpRequest, HttpResponse};
use wasm_bindgen::{JsCast, JsValue};
use web_sys::{XmlHttpRequest, XmlHttpRequestResponseType};

/// A month of games is some megabytes.
const TIMEOUT_MS: u32 = 120_000;

pub struct Browser;

fn text(error: JsValue) -> String {
    format!("{error:?}")
}

impl Http for Browser {
    /// It waits for the answer, which only a worker may do.
    // shortcut: meanwhile the worker answers nothing else; give the requests a worker of their own if that bothers
    fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String> {
        let method = if request.body.is_some() {
            "POST"
        } else {
            "GET"
        };
        let xhr = XmlHttpRequest::new().map_err(text)?;
        xhr.open_with_async(method, &request.url, false)
            .map_err(text)?;
        xhr.set_response_type(XmlHttpRequestResponseType::Arraybuffer);
        xhr.set_timeout(TIMEOUT_MS);
        for (name, value) in &request.headers {
            // the browser writes its own name, and Chess.com lets no page send the other one
            if !matches!(*name, "User-Agent" | "If-None-Match") {
                xhr.set_request_header(name, value).map_err(text)?;
            }
        }
        xhr.send_with_opt_str(request.body.as_deref())
            .map_err(text)?;
        let body = xhr.response().map_err(text)?;
        let body = body.dyn_into::<ArrayBuffer>().map_err(text)?;
        Ok(HttpResponse {
            status: xhr.status().map_err(text)?,
            // a page cannot read it: the cache of the browser uses it
            etag: None,
            body: Box::new(Cursor::new(Uint8Array::new(&body).to_vec())),
        })
    }
}
