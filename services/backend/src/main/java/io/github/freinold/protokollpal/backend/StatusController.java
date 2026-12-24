package io.github.freinold.protokollpal.backend;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/v1")
public class StatusController {

    @GetMapping("/status")
    public StatusResponse status() {
        return new StatusResponse("backend", "UP");
    }

    public record StatusResponse(String service, String status) {
    }
}
