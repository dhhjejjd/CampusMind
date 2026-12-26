package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import org.springframework.web.bind.annotation.*;
import org.springframework.http.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import jakarta.validation.ConstraintViolationException;

public record Result<T>(boolean ok,T data,String error) {
    public static <T> Result<T> success(T value){return new Result<>(true,value,null);}
}
@RestControllerAdvice
class ErrorAdvice {
    @ExceptionHandler({IllegalArgumentException.class,ConstraintViolationException.class,MethodArgumentNotValidException.class})
    ResponseEntity<Result<Void>> invalid(){return failure(400,"输入不符合要求");}
    @ExceptionHandler(SecurityException.class)
    ResponseEntity<Result<Void>> denied(){return failure(403,"当前身份无此权限");}
    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<Result<Void>> status(ResponseStatusException ex){return failure(ex.getStatusCode().value(),ex.getReason());}
    @ExceptionHandler(org.springframework.dao.DuplicateKeyException.class)
    ResponseEntity<Result<Void>> conflict(){return failure(409,"记录已存在，请刷新");}
    @ExceptionHandler({java.io.IOException.class,org.springframework.dao.DataAccessResourceFailureException.class})
    ResponseEntity<Result<Void>> unavailable(){return failure(503,"Service temporarily unavailable");}
    private ResponseEntity<Result<Void>> failure(int code,String message){
        return ResponseEntity.status(code).body(new Result<>(false,null,message));
    }
}