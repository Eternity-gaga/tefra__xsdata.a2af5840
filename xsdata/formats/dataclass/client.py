from dataclasses import dataclass, fields
from typing import Any, Dict, NamedTuple, Optional, Type, Union

from xsdata.exceptions import ClientValueError
from xsdata.formats.dataclass.context import XmlContext
from xsdata.formats.dataclass.parsers import DictDecoder, XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer
from xsdata.formats.dataclass.transports import DefaultTransport, Transport


@dataclass(frozen=True)
class Config:
    """Service configuration class.

    Attributes:
        style: The binding style
        location: The service endpoint url
        transport: The transport namespace
        soap_action: The soap action
        input: The input class
        output: The output class
    """

    style: str
    location: str
    transport: str
    soap_action: str
    input: Type
    output: Type
    encoding: Optional[str] = None

    @classmethod
    def from_service(cls, obj: Any, **kwargs: Any) -> "Config":
        """Instantiate from a generated service class.

        Args:
            obj: The service class
            **kwargs: Override the service class properties
                style: The binding style
                location: The service endpoint url
                transport: The transport namespace
                soap_action: The soap action
                input: The input class
                output: The output class

        Returns:
            A new config instance.
        """
        params = {
            f.name: kwargs[f.name] if f.name in kwargs else getattr(obj, f.name, None)
            for f in fields(cls)
        }

        return cls(**params)


class TransportTypes:
    """Transport types."""

    SOAP = "http://schemas.xmlsoap.org/soap/http"


class Client:
    """A wsdl client.

    Args:
        config: The service config instance
        transport: The transport instance
        parser: The xml parser instance
        serializer: The xml serializer instance
    """
    __slots__ = 'config', 'transport', 'parser', 'serializer'

    def __init__(self, config: Config, transport: Optional[Transport]=None,
        parser: Optional[XmlParser]=None, serializer: Optional[
        XmlSerializer]=None):
        self.config = config
        self.transport = transport or DefaultTransport()
        self.parser = parser or XmlParser(context=XmlContext())
        self.serializer = serializer or XmlSerializer()

    @classmethod
    def from_service(cls, obj: Type, **kwargs: Any) -> 'Client':
        config = Config.from_service(obj, **kwargs)
        return cls(config)

    def send(self, obj: Any, headers: Optional[Dict]=None) -> Any:
        payload = self.prepare_payload(obj)
        headers = self.prepare_headers(headers or {})
        
        response = self.transport.post(
            self.config.location,
            data=payload,
            headers=headers
        )
        
        return self.parser.from_bytes(response, self.config.output)

    def prepare_headers(self, headers: Dict) -> Dict:
        if self.config.transport not in {TransportTypes.SOAP}:
            raise ClientValueError(f"Unsupported transport: {self.config.transport}")
            
        headers = headers.copy()
        headers.update({
            "Content-Type": f'text/xml; charset="{self.config.encoding or "utf-8"}"',
            "SOAPAction": self.config.soap_action,
        })
        return headers

    def prepare_payload(self, obj: Any) -> Union[str, bytes]:
        if isinstance(obj, dict):
            decoder = DictDecoder(context=XmlContext())
            obj = decoder.decode(obj, self.config.input)
        elif not isinstance(obj, self.config.input):
            raise ClientValueError(
                f"Expected {self.config.input.__name__}, got {type(obj).__name__}"
            )
            
        return self.serializer.render(
            obj=obj,
            ns_map={None: self.config.transport},
            encoding=self.config.encoding
        )
